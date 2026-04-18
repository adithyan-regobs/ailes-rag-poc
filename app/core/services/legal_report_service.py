from typing import Optional, Dict, Any
from pydantic import UUID4
from fastapi import HTTPException
from app.models.user import User
from app.database.repositories.legal_report_repository import LegalReportRepository
from app.database.repositories.form_e_repository import FormERepository
from app.core.services.summary_service import SummaryService
from app.core.services.chat_service import ChatService
from app.core.services.prompt_loader import prompt_loader
from app.core.chat.report_service import ReportGenerationService
from app.core.rag.pipeline import RAGPipeline
from app.core.services.legal_report_schemas import (
    LegalReportResponse,
    JudgmentReportResponse,
    ExplanatoryReportResponse,
    ReportHistoryResponse,
    ReportHistoryEntry,
    ReportVersionResponse,
    ReportStatusResponse,
    CreateReportRequest,
    UpdateReportRequest,
    ReportGenerationData
)
from app.core.encryption import encrypt_field, decrypt_field
from app.core.services.langfuse_service import langfuse_service
import logging

logger = logging.getLogger(__name__)


class LegalReportService:
    def __init__(
        self,
        report_repo: LegalReportRepository,
        form_e_repo: FormERepository,
        summary_service: SummaryService,
        chat_service: ChatService = None
    ):
        self.report_repo = report_repo
        self.form_e_repo = form_e_repo
        self.summary_service = summary_service
        self.chat_service = chat_service

    async def create_reports(
        self,
        case_id: UUID4,
        user: User,
        request: CreateReportRequest
    ) -> LegalReportResponse:
        """Create new legal reports for a case"""
        
        logger.info(f"[DEBUG] create_reports called - case_id: {case_id}, user_id: {user.id}")
        
        # Check permissions
        logger.info(f"[DEBUG] Checking create access permissions...")
        if not self.report_repo.has_create_access(case_id, user.id):
            logger.warning(f"[DEBUG] User {user.id} denied access to create reports for case {case_id}")
            raise HTTPException(
                status_code=403,
                detail="You don't have permission to create reports for this case"
            )
        logger.info(f"[DEBUG] Permission check passed")
        
        # Check if reports already exist
        logger.info(f"[DEBUG] Checking for existing reports...")
        existing_report = self.report_repo.get_current_by_case_id(case_id)
        if existing_report:
            logger.warning(f"[DEBUG] Reports already exist for case {case_id}")
            raise HTTPException(
                status_code=400,
                detail="Reports already exist for this case. Use update endpoint to modify them."
            )
        logger.info(f"[DEBUG] No existing reports found")
        
        # Gather data automatically from database
        logger.info(f"[DEBUG] Gathering case data...")
        try:
            report_data = await self._gather_case_data(case_id, request)
            logger.info(f"[DEBUG] Case data gathered successfully")
        except Exception as e:
            logger.error(f"[DEBUG] Error gathering case data: {e}")
            raise


        # Generate reports using AI service
        async with ReportGenerationService() as ai_service:
            # Generate judgment report
            judgment_result = await ai_service.generate_judgment_report(
                chat_summary=report_data.chat_summary,
                form_e_data=report_data.form_e_data,
                legal_laws=report_data.legal_laws,
                advisor_client_conversation=report_data.advisor_conversation
            )


            if not judgment_result["success"]:
                raise HTTPException(
                    status_code=500,
                    detail=f"Failed to generate judgment report: {judgment_result.get('error')}"
                )
            
            # Generate explanatory report
            logger.info(f"[DEBUG] About to generate explanatory report")
            logger.info(f"[DEBUG] Judgment result success: {judgment_result['success']}")
            logger.info(f"[DEBUG] Judgment report length: {len(judgment_result['report']) if judgment_result.get('report') else 0}")
            logger.info(f"[DEBUG] Judgment report preview: {judgment_result['report'][:200] if judgment_result.get('report') else 'None'}...")
            
            explanatory_result = await ai_service.generate_explanatory_report(
                judgment_report=judgment_result["report"]
            )


            logger.info(f"[DEBUG] Explanatory result success: {explanatory_result['success']}")
            logger.info(f"[DEBUG] Explanatory result keys: {list(explanatory_result.keys())}")
            logger.info(f"[DEBUG] Full explanatory result: {explanatory_result}")

            if not explanatory_result["success"]:
                logger.warning(f"Failed to generate explanatory report for case {case_id}: {explanatory_result.get('error')}")
                explanatory_report = None
            else:
                explanatory_report = explanatory_result["report"]
                logger.info(f"[DEBUG] Generated explanatory report length: {len(explanatory_report) if explanatory_report else 0}")
                logger.info(f"[DEBUG] Explanatory report preview: {explanatory_report[:200] if explanatory_report else 'None'}...")
                logger.info(f"[DEBUG] Full explanatory report content: {explanatory_report}")

            # Log complete report generation to Langfuse (once)
            await self._log_complete_report_generation(case_id, user, report_data, judgment_result, explanatory_result)

        # Store reports in database (encrypt text fields)
        report = self.report_repo.create_report(
            case_id=case_id,
            created_by_user_id=user.id,
            judgment_report=await encrypt_field(judgment_result["report"]),
            explanatory_report=await encrypt_field(explanatory_report),
            chat_summary_used=await encrypt_field(report_data.chat_summary),
            form_e_data_used=report_data.form_e_data,  # JSONB field uses EncryptedJSONBNullable
            legal_laws_used=await encrypt_field(report_data.legal_laws)
        )
        
        logger.info(f"Legal reports created for case {case_id} by user {user.email}")
        
        return await self._convert_to_response(report, user)

    async def update_reports(
        self,
        case_id: UUID4,
        user: User,
        request: UpdateReportRequest
    ) -> LegalReportResponse:
        """Update existing legal reports for a case"""
        
        # Check permissions
        if not self.report_repo.has_create_access(case_id, user.id):
            raise HTTPException(
                status_code=403,
                detail="You don't have permission to update reports for this case"
            )
        
        # Get existing report
        existing_report = self.report_repo.get_current_by_case_id(case_id)
        if not existing_report:
            raise HTTPException(
                status_code=404,
                detail="No reports found for this case. Use create endpoint first."
            )
        
        # Gather fresh data from database
        report_data = await self._gather_case_data(case_id, request)


        # Regenerate reports using AI service
        async with ReportGenerationService() as ai_service:
            # Generate new judgment report
            judgment_result = await ai_service.generate_judgment_report(
                chat_summary=report_data.chat_summary,
                form_e_data=report_data.form_e_data,
                legal_laws=report_data.legal_laws,
                advisor_client_conversation=report_data.advisor_conversation
            )


            if not judgment_result["success"]:
                raise HTTPException(
                    status_code=500,
                    detail=f"Failed to generate updated judgment report: {judgment_result.get('error')}"
                )

            # Generate new explanatory report
            explanatory_result = await ai_service.generate_explanatory_report(
                judgment_report=judgment_result["report"]
            )

            
            if not explanatory_result["success"]:
                logger.warning(f"Failed to generate updated explanatory report for case {case_id}: {explanatory_result.get('error')}")
                explanatory_report = await decrypt_field(existing_report.explanatory_report)  # Decrypt existing to keep consistency
            else:
                explanatory_report = explanatory_result["report"]

            # Log complete report regeneration to Langfuse (once)
            await self._log_complete_report_generation(case_id, user, report_data, judgment_result, explanatory_result)

        # Update report in database (encrypt text fields)
        updated_report = self.report_repo.update_report(
            report_id=existing_report.id,
            updated_by_user_id=user.id,
            judgment_report=await encrypt_field(judgment_result["report"]),
            explanatory_report=await encrypt_field(explanatory_report),
            change_description=request.change_description or "Report regenerated with updated case data"
        )
        
        logger.info(f"Legal reports updated for case {case_id} by user {user.email}")
        
        return await self._convert_to_response(updated_report, user)

    async def _log_complete_report_generation(self, case_id: UUID4, user: User, report_data: ReportGenerationData, judgment_result: dict, explanatory_result: dict):
        """Log complete report generation to Langfuse with structured input like chat system"""
        try:
            explanatory_report = explanatory_result["report"] if explanatory_result["success"] else None

            # Structure input like chat system - show actual content in input field
            chat_input = []

            # Get the actual prompts being used for report generation
            try:
                judgment_prompt = prompt_loader.get_legal_report_prompt("judgment_report")
                explanatory_prompt = prompt_loader.get_legal_report_prompt("explanatory_report")
                logger.info(f"Retrieved legal report prompts - judgment: {len(judgment_prompt)} chars, explanatory: {len(explanatory_prompt)} chars")
            except Exception as e:
                logger.warning(f"Could not retrieve legal report prompts: {e}")
                judgment_prompt = "Legal judgment report prompt not available"
                explanatory_prompt = "Legal explanatory report prompt not available"

            # Add system message with operation context and actual prompts
            chat_input.append({
                "role": "system",
                "content": "You are generating comprehensive legal reports for a case. Generate both a formal judgment report and an explanatory report for advisor review."
            })

            # Add the actual prompts being used
            chat_input.append({
                "role": "system",
                "content": f"📋 **JUDGMENT REPORT PROMPT:**\n{judgment_prompt}"
            })

            chat_input.append({
                "role": "system",
                "content": f"📋 **EXPLANATORY REPORT PROMPT:**\n{explanatory_prompt}"
            })

            # Get actual chat history for this case if chat_service is available
            actual_chat_history = []
            if self.chat_service:
                try:
                    # Get case chat history with context from database
                    chat_history_response = await self.chat_service.get_case_chat_with_context(
                        case_id=case_id,
                        user_id=user.id,
                        user_role=user.role.value,
                        include_general_context=True,
                        limit=50  # Get more messages for complete context
                    )

                    for message in reversed(chat_history_response.messages):  # Reverse to get chronological order
                        if message.role == "user":
                            actual_chat_history.append({
                                "role": "user",
                                "content": message.content
                            })
                        elif message.role == "assistant":
                            actual_chat_history.append({
                                "role": "assistant",
                                "content": message.content
                            })
                        elif message.role == "system":
                            actual_chat_history.append({
                                "role": "system",
                                "content": message.content
                            })

                    logger.info(f"Retrieved {len(actual_chat_history)} chat messages for report generation logging")

                except Exception as e:
                    logger.warning(f"Could not retrieve chat history for case {case_id}: {e}")
                    actual_chat_history = []

            # Add actual chat history if available
            if actual_chat_history:
                chat_input.append({
                    "role": "system",
                    "content": f"💬 **ACTUAL CHAT HISTORY ({len(actual_chat_history)} messages):**"
                })
                # Add the actual chat messages
                chat_input.extend(actual_chat_history)
            elif report_data.chat_summary:
                # Fallback to summary if chat history not available
                chat_input.append({
                    "role": "system",
                    "content": f"📋 **CHAT CONVERSATION SUMMARY:**\n{report_data.chat_summary}"
                })

            # Add Form E data if available
            if report_data.form_e_data:
                form_e_text = self._format_form_e_data(report_data.form_e_data)
                chat_input.append({
                    "role": "system",
                    "content": f"📊 **FORM E FINANCIAL DATA:**\n{form_e_text}"
                })

            # Add legal laws if available
            if report_data.legal_laws:
                chat_input.append({
                    "role": "system",
                    "content": f"⚖️ **RELEVANT LEGAL LAWS:**\n{report_data.legal_laws}"
                })

            # Add advisor conversation if available (this is different from actual chat history)
            if report_data.advisor_conversation:
                chat_input.append({
                    "role": "system",
                    "content": f"💼 **ADVISOR-CLIENT CONSULTATION NOTES:**\n{report_data.advisor_conversation}"
                })

            # Add user request
            chat_input.append({
                "role": "user",
                "content": f"Generate comprehensive legal reports for case {case_id}. Create both a formal judgment report and an explanatory report with advisor-friendly styling."
            })

            # Metadata for filtering and tracking
            metadata = {
                "case_id": str(case_id),
                "user_id": str(user.id),
                "user_name": f"{user.first_name} {user.last_name}".strip(),
                "user_role": user.role,
                "operation": "generate_legal_reports",
                "chat_type": "legal_report_generation",
                "model_used": "vertex-ai-vllm",

                # Output tracking
                "judgment_report": {
                    "success": judgment_result["success"],
                    "generated_at": judgment_result.get("generated_at"),
                    "output_length": len(judgment_result["report"]) if judgment_result.get("report") else 0,
                    "error": judgment_result.get("error") if not judgment_result["success"] else None
                },
                "explanatory_report": {
                    "success": explanatory_result["success"],
                    "generated_at": explanatory_result.get("generated_at"),
                    "output_length": len(explanatory_report) if explanatory_report else 0,
                    "error": explanatory_result.get("error") if not explanatory_result["success"] else None
                },

                # Overall success
                "overall_success": judgment_result["success"] and explanatory_result["success"]
            }

            # Create response showing both reports like chat system
            if judgment_result["success"] and explanatory_result["success"]:
                ai_response = f"**JUDGMENT REPORT:**\n{judgment_result['report']}\n\n**EXPLANATORY REPORT:**\n{explanatory_report}"
            elif judgment_result["success"]:
                ai_response = f"**JUDGMENT REPORT:**\n{judgment_result['report']}\n\n**EXPLANATORY REPORT ERROR:** {explanatory_result.get('error')}"
            else:
                ai_response = f"**REPORT GENERATION FAILED:** {judgment_result.get('error')}"

            # Use the direct method from langfuse_service to pass chat_input properly
            await self._log_to_langfuse_with_chat_input(chat_input, ai_response, metadata)

        except Exception as e:
            logger.error(f"Failed to log complete report generation: {e}")

    async def _log_to_langfuse_with_chat_input(self, chat_input, ai_response, metadata):
        """Direct logging to Langfuse with structured chat input"""
        try:
            # Convert our chat_input format to match the langfuse service expectations
            # The langfuse service expects the input parameter to be the chat_input array directly
            # and it looks for conversation_messages to override the input format

            # Create mock conversation messages in the format expected by langfuse_service
            class MockMessage:
                def __init__(self, role, content):
                    self.content = content
                    if role == "system":
                        self.__class__.__name__ = "SystemMessage"
                    elif role == "user":
                        self.__class__.__name__ = "HumanMessage"
                    elif role == "assistant":
                        self.__class__.__name__ = "AIMessage"

            # Convert chat_input to mock conversation_messages format
            conversation_messages = []
            for msg in chat_input:
                conversation_messages.append(MockMessage(msg["role"], msg["content"]))

            # Update metadata to include conversation_messages like regular chat system
            metadata["conversation_messages"] = conversation_messages

            # Extract system prompt if available
            system_messages = [msg["content"] for msg in chat_input if msg["role"] == "system"]
            metadata["system_prompt"] = system_messages[0] if system_messages else ""

            # Use the langfuse service with our structured conversation messages
            await langfuse_service.log_chat_interaction(
                user_query="Generate legal reports",  # This is used as fallback, but conversation_messages take precedence
                ai_response=ai_response,
                metadata=metadata
            )
        except Exception as e:
            logger.error(f"Failed to log to Langfuse with chat input: {e}")

    def _format_form_e_data(self, form_e_data: Dict[str, Any]) -> str:
        """Format Form E data into readable text for Langfuse logging"""
        sections = []

        if form_e_data.get('general_information'):
            sections.append(f"General Information: {form_e_data['general_information']}")

        if form_e_data.get('financial_details'):
            sections.append(f"Financial Details: {form_e_data['financial_details']}")

        if form_e_data.get('other_information'):
            sections.append(f"Other Information: {form_e_data['other_information']}")

        if form_e_data.get('sought_outcome'):
            sections.append(f"Sought Outcome: {form_e_data['sought_outcome']}")

        return "\n".join(sections)

    async def get_current_reports(self, case_id: UUID4, user: User) -> Optional[LegalReportResponse]:
        """Get current legal reports for a case"""
        
        # Check basic access (judgment access for now, explanatory filtered later)
        if not self.report_repo.has_judgment_access(case_id, user.id):
            raise HTTPException(
                status_code=403,
                detail="You don't have permission to access reports for this case"
            )
        
        report = self.report_repo.get_current_by_case_id(case_id)
        if not report:
            return None
        
        return await self._convert_to_response(report, user)

    async def get_judgment_report(self, case_id: UUID4, user: User) -> Optional[JudgmentReportResponse]:
        """Get judgment report only"""
        
        if not self.report_repo.has_judgment_access(case_id, user.id):
            raise HTTPException(
                status_code=403,
                detail="You don't have permission to access the judgment report for this case"
            )
        
        report = self.report_repo.get_current_by_case_id(case_id)
        if not report:
            return None
        
        return JudgmentReportResponse(
            id=report.id,
            case_id=report.case_id,
            judgment_report=await decrypt_field(report.judgment_report),
            version=report.version,
            created_at=report.created_at,
            updated_at=report.updated_at
        )

    async def get_explanatory_report(self, case_id: UUID4, user: User) -> Optional[ExplanatoryReportResponse]:
        """Get explanatory report only (advisor only)"""
        
        if not self.report_repo.has_explanatory_access(case_id, user.id):
            raise HTTPException(
                status_code=403,
                detail="You don't have permission to access the explanatory report for this case"
            )
        
        report = self.report_repo.get_current_by_case_id(case_id)
        if not report or not report.explanatory_report:
            return None
        
        return ExplanatoryReportResponse(
            id=report.id,
            case_id=report.case_id,
            explanatory_report=await decrypt_field(report.explanatory_report),
            version=report.version,
            created_at=report.created_at,
            updated_at=report.updated_at
        )

    def get_report_history(self, case_id: UUID4, user: User) -> ReportHistoryResponse:
        """Get report change history"""
        
        if not self.report_repo.has_judgment_access(case_id, user.id):
            raise HTTPException(
                status_code=403,
                detail="You don't have permission to view report history for this case"
            )
        
        current_report = self.report_repo.get_current_by_case_id(case_id)
        current_version = current_report.version if current_report else 0
        
        history_with_users = self.report_repo.get_history_with_users(case_id)
        
        history_entries = []
        for history, history_user in history_with_users:
            history_entries.append(ReportHistoryEntry(
                id=history.id,
                version=history.version,
                change_description=history.change_description,
                changed_fields=history.changed_fields or [],
                created_at=history.created_at,
                changed_by_user_name=f"{history_user.first_name} {history_user.last_name}".strip()
            ))
        
        return ReportHistoryResponse(
            case_id=case_id,
            current_version=current_version,
            history=history_entries
        )

    async def get_report_version(self, case_id: UUID4, version: int, user: User) -> ReportVersionResponse:
        """Get specific version of reports"""
        
        if not self.report_repo.has_judgment_access(case_id, user.id):
            raise HTTPException(
                status_code=403,
                detail="You don't have permission to view report history for this case"
            )
        
        history_entry = self.report_repo.get_version(case_id, version)
        if not history_entry:
            raise HTTPException(status_code=404, detail="Version not found")
        
        # Get user who made the change
        changed_by_user = self.report_repo.get_user_by_id(history_entry.changed_by_user_id)
        user_name = f"{changed_by_user.first_name} {changed_by_user.last_name}".strip() if changed_by_user else "Unknown"
        
        # Decrypt and filter explanatory report based on permissions
        explanatory_report = None
        if history_entry.explanatory_report and self.report_repo.has_explanatory_access(case_id, user.id):
            explanatory_report = await decrypt_field(history_entry.explanatory_report)
        
        return ReportVersionResponse(
            version=history_entry.version,
            judgment_report=await decrypt_field(history_entry.judgment_report),
            explanatory_report=explanatory_report,
            created_at=history_entry.created_at,
            changed_by_user_name=user_name
        )

    def get_report_status(self, case_id: UUID4, user: User) -> ReportStatusResponse:
        """Get report status and user permissions - never throws exceptions"""
        
        try:
            # Check if case exists and user has basic access
            case = self.report_repo.get_case_by_id(case_id)
            if not case:
                # Return status indicating no access instead of throwing exception
                logger.info(f"[DEBUG] Case {case_id} not found in database")
                return ReportStatusResponse(
                    case_id=case_id,
                    has_reports=False,
                    current_version=None,
                    last_updated=None,
                    created_by=None,
                    judgment_report_available=False,
                    explanatory_report_available=False,
                    user_can_access_judgment=False,
                    user_can_access_explanatory=False,
                    user_can_create_update=False
                )
            
            logger.info(f"[DEBUG] Case {case_id} found, checking reports and permissions")
            report = self.report_repo.get_current_by_case_id(case_id)
            
            # Get user permissions - always return status, don't throw exceptions
            can_access_judgment = self.report_repo.has_judgment_access(case_id, user.id)
            can_access_explanatory = self.report_repo.has_explanatory_access(case_id, user.id)
            can_create_update = self.report_repo.has_create_access(case_id, user.id)
            
            logger.info(f"[DEBUG] Permissions - judgment: {can_access_judgment}, explanatory: {can_access_explanatory}, create: {can_create_update}")
            
            # Get creator info
            created_by_name = None
            if report:
                try:
                    creator = self.report_repo.get_user_by_id(report.created_by_user_id)
                    created_by_name = f"{creator.first_name} {creator.last_name}".strip() if creator else "Unknown"
                except Exception as e:
                    logger.warning(f"[DEBUG] Could not get creator info: {e}")
                    created_by_name = "Unknown"
            
            result = ReportStatusResponse(
                case_id=case_id,
                has_reports=report is not None,
                current_version=report.version if report else None,
                last_updated=report.updated_at if report else None,
                created_by=created_by_name,
                judgment_report_available=bool(report and report.judgment_report),
                explanatory_report_available=bool(report and report.explanatory_report),
                user_can_access_judgment=can_access_judgment,
                user_can_access_explanatory=can_access_explanatory,
                user_can_create_update=can_create_update
            )
            
            logger.info(f"[DEBUG] Returning status response: {result}")
            return result
            
        except Exception as e:
            logger.error(f"[DEBUG] Exception in get_report_status: {e}")
            import traceback
            logger.error(f"[DEBUG] Traceback: {traceback.format_exc()}")
            # Return fallback response even if something unexpected happens
            return ReportStatusResponse(
                case_id=case_id,
                has_reports=False,
                current_version=None,
                last_updated=None,
                created_by=None,
                judgment_report_available=False,
                explanatory_report_available=False,
                user_can_access_judgment=False,
                user_can_access_explanatory=False,
                user_can_create_update=False
            )

    async def _gather_case_data(self, case_id: UUID4, request) -> ReportGenerationData:
        """Automatically gather all data needed for report generation"""
        
        logger.info(f"[DEBUG] _gather_case_data called for case {case_id}")
        
        # Get chat summary (required)
        logger.info(f"[DEBUG] Getting chat summary...")
        try:
            # Use the new case-specific method
            chat_summary = await self.summary_service.get_case_summary(str(case_id))
            logger.info(f"[DEBUG] Chat summary retrieved: {len(chat_summary) if chat_summary else 0} characters")
        except Exception as e:
            logger.error(f"[DEBUG] Error getting chat summary for case {case_id}: {e}")
            logger.warning(f"Could not get chat summary for case {case_id}: {e}")
            chat_summary = "Unable to retrieve conversation summary for this case."
        
        # Get Form E data
        form_e_data = None
        try:
            form_e = await self.form_e_repo.get_by_case_id(case_id)
            if form_e:
                form_e_data = {
                    "general_information": form_e.general_information,
                    "financial_details": form_e.financial_details,
                    "other_information": form_e.other_information,
                    "sought_outcome": form_e.sought_outcome
                }
        except Exception as e:
            logger.warning(f"Could not get Form E data for case {case_id}: {e}")
        
        # Get legal laws context via RAG
        legal_laws = None
        if hasattr(request, 'include_legal_laws') and request.include_legal_laws:
            if hasattr(request, 'legal_laws_context') and request.legal_laws_context:
                legal_laws = request.legal_laws_context
            else:
                # Use RAG pipeline to retrieve relevant legal context
                try:
                    rag_pipeline = RAGPipeline()
                    # Build a search query from case data
                    rag_query = f"UK family law relevant to: {chat_summary[:500]}" if chat_summary else "UK family law divorce financial remedy"
                    rag_result = await rag_pipeline.run(
                        query=rag_query,
                        chat_type="report",
                        skip_detection=True,
                    )
                    if rag_result.context and rag_result.context.context_text:
                        legal_laws = rag_result.context.context_text
                        logger.info(f"[REPORT] RAG retrieved {len(rag_result.context.sources)} legal sources")
                    else:
                        logger.info("[REPORT] RAG returned no results, using default legal context")
                        legal_laws = self._default_legal_context()
                except Exception as e:
                    logger.warning(f"[REPORT] RAG retrieval failed: {e}, using default legal context")
                    legal_laws = self._default_legal_context()
        
        # Get advisor-client conversation (placeholder for now)
        advisor_conversation = None
        try:
            case = self.report_repo.get_case_by_id(case_id)
            if case and case.advisor_id:
                advisor_conversation = "Recent advisor-client consultation notes would be included here based on case communications."
        except Exception as e:
            logger.warning(f"Could not get advisor conversation for case {case_id}: {e}")
        
        return ReportGenerationData(
            chat_summary=chat_summary,
            form_e_data=form_e_data,
            legal_laws=legal_laws,
            advisor_conversation=advisor_conversation
        )

    def _default_legal_context(self) -> str:
        """Fallback legal context when RAG is unavailable."""
        return """Relevant UK Family Law:
- Matrimonial Causes Act 1973
- Children Act 1989
- Family Procedure Rules 2010
- Financial Remedy provisions
- Form E disclosure requirements"""

    async def _convert_to_response(self, report, user: User) -> LegalReportResponse:
        """Convert database model to response, filtering based on user permissions"""
        
        # Get creator name
        creator = self.report_repo.get_user_by_id(report.created_by_user_id)
        creator_name = f"{creator.first_name} {creator.last_name}".strip() if creator else "Unknown"
        
        # Decrypt and filter explanatory report based on permissions
        explanatory_report = None
        if report.explanatory_report and self.report_repo.has_explanatory_access(report.case_id, user.id):
            explanatory_report = await decrypt_field(report.explanatory_report)
        
        return LegalReportResponse(
            id=report.id,
            case_id=report.case_id,
            judgment_report=await decrypt_field(report.judgment_report),
            explanatory_report=explanatory_report,
            version=report.version,
            is_current=report.is_current,
            status=report.status,
            created_at=report.created_at,
            updated_at=report.updated_at,
            created_by_user_name=creator_name
        )
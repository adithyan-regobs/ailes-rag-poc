import asyncio
import json
from typing import AsyncIterator, Optional, Dict, Any, List
import httpx
import os
from google.auth import default
from google.auth.transport.requests import Request
from app.config.settings import settings
from app.core.services.prompt_loader import prompt_loader
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

class ReportGenerationService:
    def __init__(self):
        self.project_id = settings.GOOGLE_CLOUD_PROJECT
        self.location = settings.VERTEX_AI_LOCATION
        self.endpoint_id = settings.VERTEX_AI_ENDPOINT_ID
        
        # Build the Vertex AI endpoint URL
        self.base_url = f"https://{self.location}-aiplatform.googleapis.com/v1/projects/{self.project_id}/locations/{self.location}/endpoints/{self.endpoint_id}:predict"
        
        # Initialize auth for Google Cloud
        try:
            self.credentials, _ = default()
        except Exception as e:
            logger.warning(f"[VERTEX_AI] Could not initialize Google Cloud credentials: {e}")
            self.credentials = None
            
        # Shared HTTP client for connection pooling
        self.client = httpx.AsyncClient(timeout=300.0)  # 5 minutes timeout for report generation
        
    async def __aenter__(self):
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.client.aclose()

    def _build_judgment_prompt(
        self,
        chat_summary: str,
        form_e_data: Optional[Dict[str, Any]] = None,
        legal_laws: Optional[str] = None,
        advisor_client_conversation: Optional[str] = None
    ) -> str:
        """
        Build a prompt for generating legal judgment report using chat header format
        """
        system_prompt = prompt_loader.get_legal_report_prompt("judgment_report")

        # Build context from all data sources
        context_parts = []

        if chat_summary:
            context_parts.append(f"**CHAT CONVERSATION SUMMARY:**\n{chat_summary}")

        if form_e_data:
            form_e_text = self._format_form_e_data(form_e_data)
            context_parts.append(f"**FORM E:**\n{form_e_text}")

        if legal_laws:
            context_parts.append(f"**RELEVANT LEGAL LAWS:**\n{legal_laws}")

        if advisor_client_conversation:
            context_parts.append(f"**ADVISOR-CLIENT CONVERSATION:**\n{advisor_client_conversation}")

        context = "\n\n".join(context_parts)

        # Format with proper chat headers
        final_prompt = f"<|start_header_id|>system<|end_header_id|>\n{system_prompt}\n\n**CASE INFORMATION TO ANALYZE:**\n\n{context}<|eot_id|><|start_header_id|>assistant<|end_header_id|>"

        return final_prompt

    def _build_explanatory_prompt(self, judgment_report: str) -> str:
        """
        Build a prompt for generating explanatory report using chat header format
        """
        system_prompt = prompt_loader.get_legal_report_prompt("explanatory_report")

        logger.info(f"[VERTEX_AI] Building explanatory prompt")
        logger.info(f"[VERTEX_AI] System prompt length: {len(system_prompt)}")
        logger.info(f"[VERTEX_AI] System prompt content: {system_prompt[:500]}...")
        logger.info(f"[VERTEX_AI] Judgment report length: {len(judgment_report) if judgment_report else 0}")
        logger.info(f"[VERTEX_AI] Judgment report preview: {judgment_report[:200] if judgment_report else 'None'}...")

        # Format with proper chat headers
        final_prompt = f"<|start_header_id|>system<|end_header_id|>\n{system_prompt}\n\n**JUDGMENT REPORT TO CONVERT:**\n\n{judgment_report}<|eot_id|><|start_header_id|>assistant<|end_header_id|>"

        logger.info(f"[VERTEX_AI] Final explanatory prompt length: {len(final_prompt)}")
        logger.info(f"[VERTEX_AI] Final explanatory prompt preview: {final_prompt[:300]}...")

        return final_prompt

    def _format_form_e_data(self, form_e_data: Dict[str, Any]) -> str:
        """Format Form E data into readable text for prompt"""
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

    async def _get_auth_token(self) -> Optional[str]:
        """Get authentication token for Google Cloud"""
        if not self.credentials:
            return None
        
        try:
            if not self.credentials.valid:
                await asyncio.get_event_loop().run_in_executor(
                    None, self.credentials.refresh, Request()
                )
            return self.credentials.token
        except Exception as e:
            logger.error(f"[VERTEX_AI] Error getting auth token: {e}")
            return None

    async def generate_judgment_report(
        self,
        chat_summary: str,
        form_e_data: Optional[Dict[str, Any]] = None,
        legal_laws: Optional[str] = None,
        advisor_client_conversation: Optional[str] = None,
        max_tokens: int = 2048,
        temperature: float = 0.3  # Lower temperature for more consistent legal analysis
    ) -> Dict[str, Any]:
        """
        Generate judgment report based on case information
        """
        try:
            logger.info(f"[VERTEX_AI] Starting judgment report generation")
            prompt = self._build_judgment_prompt(
                chat_summary, form_e_data, legal_laws, advisor_client_conversation
            )
            logger.info(f"[VERTEX_AI] Prompt built, length: {len(prompt)} characters")
            
            auth_token = await self._get_auth_token()
            logger.info(f"[VERTEX_AI] Auth token obtained: {bool(auth_token)}")
            
            headers = {
                "Content-Type": "application/json",
            }
            
            if auth_token:
                headers["Authorization"] = f"Bearer {auth_token}"
            
            payload = {
                "instances": [{
                    "prompt": prompt,
                    "max_tokens": max_tokens,
                    "temperature": temperature
                }]
            }
            
            response = await self.client.post(
                self.base_url,
                headers=headers,
                json=payload
            )
            
            if response.status_code != 200:
                error_text = ""
                try:
                    error_text = response.text
                    logger.error(f"[VERTEX_AI] API error details: {error_text}")
                    logger.error(f"[VERTEX_AI] Request payload: {payload}")
                    logger.error(f"[VERTEX_AI] Request headers: {headers}")
                    logger.error(f"[VERTEX_AI] Endpoint URL: {self.base_url}")
                except Exception as e:
                    logger.error(f"[VERTEX_AI] Error getting response text: {e}")
                logger.error(f"[VERTEX_AI] API failed with status {response.status_code}")
                return {
                    "success": False,
                    "error": f"API request failed with status {response.status_code}: {error_text}",
                    "type": "judgment_report"
                }
            
            response_data = response.json()
            report_content = self._extract_response_content(response_data)
            
            return {
                "success": True,
                "report": report_content,
                "generated_at": datetime.utcnow().isoformat(),
                "type": "judgment_report"
            }
            
        except Exception as e:
            logger.error(f"[VERTEX_AI] Exception generating judgment report: {e}")
            logger.error(f"[VERTEX_AI] Exception type: {type(e)}")
            import traceback
            logger.error(f"[VERTEX_AI] Traceback: {traceback.format_exc()}")
            return {
                "success": False,
                "error": str(e),
                "type": "judgment_report"
            }

    async def generate_explanatory_report(
        self,
        judgment_report: str,
        max_tokens: int = 2048,
        temperature: float = 0.3
    ) -> Dict[str, Any]:
        """
        Generate explanatory report based on judgment report
        """
        try:
            prompt = self._build_explanatory_prompt(judgment_report)
            logger.info(f"[EXPLANATORY_REPORT] Prompt built, length: {len(prompt)} characters")
            auth_token = await self._get_auth_token()
            
            headers = {
                "Content-Type": "application/json",
            }
            
            if auth_token:
                headers["Authorization"] = f"Bearer {auth_token}"
            
            payload = {
                "instances": [{
                    "prompt": prompt,
                    "max_tokens": max_tokens,
                    "temperature": temperature
                }]
            }
            
            response = await self.client.post(
                self.base_url,
                headers=headers,
                json=payload
            )
            
            if response.status_code != 200:
                return {
                    "success": False,
                    "error": f"API request failed with status {response.status_code}",
                    "type": "explanatory_report"
                }
            
            response_data = response.json()
            logger.info(f"[EXPLANATORY_REPORT] Raw API response: {response_data}")
            
            report_content = self._extract_response_content(response_data)
            logger.info(f"[EXPLANATORY_REPORT] Extracted content length: {len(report_content) if report_content else 0}")
            logger.info(f"[EXPLANATORY_REPORT] Extracted content preview: {report_content[:300] if report_content else 'None'}...")
            
            return {
                "success": True,
                "report": report_content,
                "generated_at": datetime.utcnow().isoformat(),
                "type": "explanatory_report"
            }
            
        except Exception as e:
            logger.error(f"[VERTEX_AI] Exception generating explanatory report: {e}")
            logger.error(f"[VERTEX_AI] Exception type: {type(e)}")
            import traceback
            logger.error(f"[VERTEX_AI] Traceback: {traceback.format_exc()}")
            return {
                "success": False,
                "error": str(e),
                "type": "explanatory_report"
            }

    def _extract_response_content(self, response_data: Dict[str, Any]) -> str:
        """Extract content from Vertex AI response"""
        if "predictions" in response_data:
            predictions = response_data.get("predictions", [])
            if predictions and isinstance(predictions[0], dict):
                prediction = predictions[0]
                if "generated_text" in prediction:
                    return prediction["generated_text"]
                elif "text" in prediction:
                    return prediction["text"]
                elif "content" in prediction:
                    return prediction["content"]
                else:
                    return str(prediction) if not isinstance(prediction, dict) else ""
        return ""


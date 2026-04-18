import asyncio
import json
from typing import AsyncIterator, Optional, Dict, Any
import httpx
import os
from google.auth import default
from google.auth.transport.requests import Request
from app.config.settings import settings
import logging

logger = logging.getLogger(__name__)

class VertexAIService:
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
            logger.warning(f"[VERTEX AI] Could not initialize Google Cloud credentials: {e}")
            self.credentials = None
            
        # Shared HTTP client for connection pooling
        self.client = httpx.AsyncClient(timeout=60.0)
        
    async def __aenter__(self):
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.client.aclose()

    def _build_prompt(self, query: str, user_id: str, system_message: Optional[str] = None, messages: Optional[list] = None, rag_context: Optional[str] = None) -> str:
        """
        Build a prompt for the Vertex AI model using Llama chat template format with conversation history.
        Optionally injects RAG context before the latest user message.
        """
        # Start with the opening tag
        prompt = "<|begin_of_text|>"

        # If we have full messages from LangGraph, build the complete conversation
        if messages:
            for msg in messages:
                msg_type = msg.__class__.__name__
                content = getattr(msg, 'content', '')

                if msg_type == "SystemMessage":
                    prompt += f"<|start_header_id|>system<|end_header_id|>\n{content}<|eot_id|>"
                elif msg_type == "HumanMessage":
                    prompt += f"<|start_header_id|>user<|end_header_id|>\n{content}<|eot_id|>"
                elif msg_type == "AIMessage":
                    prompt += f"<|start_header_id|>assistant<|end_header_id|>\n{content}<|eot_id|>"

            # Inject RAG context as a system message before the assistant response
            if rag_context:
                rag_instruction = (
                    "Use the following legal context to inform your response. "
                    "Cite specific statutes or cases when relevant. "
                    "If the context is not relevant to the question, ignore it.\n\n"
                    f"{rag_context}"
                )
                prompt += f"<|start_header_id|>system<|end_header_id|>\n{rag_instruction}<|eot_id|>"

            # Add the assistant header for the new response
            prompt += "<|start_header_id|>assistant<|end_header_id|>\n"

        else:
            # Fallback to old method if no messages provided
            if system_message:
                system_prompt = system_message
            else:
                # Default system prompt
                system_prompt = """You are a helpful AI assistant for a legal platform called Ailes.

                Guidelines:
                - Provide helpful legal information but always recommend consulting with qualified legal professionals
                - Be concise and clear in your responses with proper paragraph breaks
                - Format your response with short paragraphs (2-3 sentences each) for better readability
                - Use numbered lists or bullet points when appropriate
                - If a question is outside legal scope, politely redirect to legal matters
                - Maintain a professional and supportive tone
                - Keep the response short and no repetition.
                """

            prompt += f"<|start_header_id|>system<|end_header_id|>\n{system_prompt}<|eot_id|><|start_header_id|>user<|end_header_id|>\n{query}<|eot_id|><|start_header_id|>assistant<|end_header_id|>\n"

        return prompt

    async def _get_auth_token(self) -> Optional[str]:
        """Get authentication token for Google Cloud"""
        if not self.credentials:
            return None
        
        try:
            if not self.credentials.valid:
                # Run sync refresh in thread pool to avoid blocking
                await asyncio.get_event_loop().run_in_executor(
                    None, self.credentials.refresh, Request()
                )
            return self.credentials.token
        except Exception as e:
            logger.error(f"[VERTEX AI] Error getting auth token: {e}")
            return None

    async def get_chat_response(
        self,
        query: str,
        user_id: str,
        conversation_id: Optional[str] = None,
        max_tokens: int = 100,
        temperature: float = 0.8,
        system_message: Optional[str] = None,
        messages: Optional[list] = None,
        rag_context: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get complete chat response from Vertex AI (non-streaming)
        """
        try:
            # Build the prompt (with optional RAG context)
            prompt = self._build_prompt(query, user_id, system_message, messages, rag_context)

            logger.info(f"[VERTEX AI] Built prompt with system_message: {bool(system_message)}")
            logger.info(f"[VERTEX AI] Prompt length: {len(prompt)} chars")
            logger.info(f"[VERTEX AI] Prompt preview: {prompt[:300]}...")

            # Get auth token
            auth_token = await self._get_auth_token()
            
            # Prepare headers
            headers = {
                "Content-Type": "application/json",
            }
            
            if auth_token:
                headers["Authorization"] = f"Bearer {auth_token}"
            
            # Prepare payload for Vertex AI custom VLLM endpoint with Llama format
            payload = {
                "instances": [{
                    "prompt": prompt
                }],
                "parameters": {
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "top_p": 0.95,
                    "top_k": 40,
                    "stop": ["<|eot_id|>", "User:", "Assistant:", "\n\n\n"]
                }
            }
            
            conv_id = conversation_id or f"conv_{user_id}_{asyncio.get_event_loop().time()}"
            
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    self.base_url,
                    headers=headers,
                    json=payload
                )
                
                if response.status_code != 200:
                    logger.error(f"[VERTEX AI] API request failed with status {response.status_code}: {response.text}")
                    return {
                        "response": "I apologize, but I'm having trouble connecting to the AI service right now. Please try again later.",
                        "conversation_id": conv_id,
                        "user_id": user_id,
                        "error": f"API request failed with status {response.status_code}"
                    }
                
                # Parse the Vertex AI response
                response_data = response.json()
                
                # Extract content from Vertex AI response format
                full_text = ""
                if "predictions" in response_data:
                    predictions = response_data.get("predictions", [])
                    if predictions and isinstance(predictions[0], dict):
                        # Handle different possible response formats from VLLM
                        prediction = predictions[0]
                        if "generated_text" in prediction:
                            full_text = prediction["generated_text"]
                        elif "text" in prediction:
                            full_text = prediction["text"]
                        elif "content" in prediction:
                            full_text = prediction["content"]
                        else:
                            # If it's a string prediction
                            full_text = str(prediction) if not isinstance(prediction, dict) else ""
                
                return {
                    "response": full_text if full_text else "I couldn't generate a response. Please try again.",
                    "conversation_id": conv_id,
                    "user_id": user_id
                }
                
        except Exception as e:
            # Return error message instead of mock response when service unavailable
            logger.error(f"[VERTEX AI] Service error: {e}")
            return {
                "response": "I apologize, but our AI service is currently unavailable. Please try again later or contact support if the issue persists.",
                "conversation_id": conversation_id or f"conv_{user_id}_{asyncio.get_event_loop().time()}",
                "user_id": user_id,
                "error": f"Vertex AI service unavailable: {str(e)}"
            }

    async def _get_mock_response(
        self,
        query: str,
        user_id: str,
        conversation_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Mock response for development/testing (non-streaming)
        """
        mock_response = f"Thank you for your question about '{query}'.\n\nThis is a mock response with proper formatting. Each paragraph is separated for better readability.\n\nIn production, this would be handled by Vertex AI with comprehensive legal assistance capabilities, providing well-structured and professional responses."
        
        return {
            "response": mock_response,
            "conversation_id": conversation_id or f"conv_{user_id}_{asyncio.get_event_loop().time()}",
            "user_id": user_id
        }

    async def stream_chat_response(
        self,
        query: str,
        user_id: str,
        conversation_id: Optional[str] = None,
        max_tokens: int = 100,
        temperature: float = 0.9,
        system_message: Optional[str] = None,
        messages: Optional[list] = None
    ) -> AsyncIterator[Dict[str, Any]]:
        """
        Stream chat response from custom VLLM Vertex AI deployment
        """
        try:
            # Build the prompt
            prompt = self._build_prompt(query, user_id, system_message, messages)
            
            # Get auth token
            auth_token = await self._get_auth_token()
            
            # Prepare headers
            headers = {
                "Content-Type": "application/json",
            }
            
            if auth_token:
                headers["Authorization"] = f"Bearer {auth_token}"
            
            # Prepare payload for Vertex AI custom VLLM endpoint with Llama format
            payload = {
                "instances": [{
                    "prompt": prompt
                }],
                "parameters": {
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "top_p": 0.95,
                    "top_k": 40,
                    "stop": ["<|eot_id|>", "User:", "Assistant:", "\n\n\n"]
                }
            }
            
            conv_id = conversation_id or f"conv_{user_id}_{asyncio.get_event_loop().time()}"
            
            response = await self.client.post(
                self.base_url,
                headers=headers,
                json=payload
            )
            
            if response.status_code != 200:
                error_data = {
                    "type": "error",
                    "message": f"API request failed with status {response.status_code}",
                    "conversation_id": conv_id,
                    "user_id": user_id
                }
                yield error_data
                return
            
            # Parse the Vertex AI response
            response_data = response.json()
            
            # Extract content from Vertex AI response format
            full_text = ""
            if "predictions" in response_data:
                predictions = response_data.get("predictions", [])
                if predictions and isinstance(predictions[0], dict):
                    # Handle different possible response formats from VLLM
                    prediction = predictions[0]
                    if "generated_text" in prediction:
                        full_text = prediction["generated_text"]
                    elif "text" in prediction:
                        full_text = prediction["text"]
                    elif "content" in prediction:
                        full_text = prediction["content"]
                    else:
                        # If it's a string prediction
                        full_text = str(prediction) if not isinstance(prediction, dict) else ""
                
            # Simulate token-by-token streaming
            if full_text:
                words = full_text.split()
                accumulated_text = ""
                
                for i, word in enumerate(words):
                    if i > 0:
                        accumulated_text += " "
                    accumulated_text += word
                    
                    chunk_response = {
                        "type": "chunk",
                        "content": word if i == 0 else " " + word,
                        "conversation_id": conv_id,
                        "user_id": user_id
                    }
                    
                    yield chunk_response
                    await asyncio.sleep(0.05)  # Simulate streaming delay
            else:
                # No content received
                error_data = {
                    "type": "error",
                    "message": "No content received from Vertex AI",
                    "conversation_id": conv_id,
                    "user_id": user_id
                }
                yield error_data
            
        except Exception as e:
            # Return error message instead of mock response when service unavailable
            logger.error(f"[VERTEX AI] Streaming service error: {e}")
            error_data = {
                "type": "error",
                "message": "Our AI service is currently unavailable. Please try again later or contact support if the issue persists.",
                "conversation_id": conversation_id or f"conv_{user_id}_{asyncio.get_event_loop().time()}",
                "user_id": user_id,
                "error": f"Vertex AI service unavailable: {str(e)}"
            }
            yield error_data

    async def _mock_streaming_response(
        self,
        query: str,
        user_id: str,
        conversation_id: Optional[str] = None
    ) -> AsyncIterator[Dict[str, Any]]:
        """
        Mock streaming response for development/testing
        """
        mock_response = f"Thank you for your question about '{query}'.\n\nThis is a mock response with proper formatting. Each paragraph is separated for better readability.\n\nIn production, this would be handled by Vertex AI with comprehensive legal assistance capabilities, providing well-structured and professional responses."
        
        words = mock_response.split()
        accumulated_text = ""
        
        for i, word in enumerate(words):
            if i > 0:
                accumulated_text += " "
            accumulated_text += word
            
            chunk_data = {
                "type": "chunk",
                "content": word if i == 0 else " " + word,
                "conversation_id": conversation_id or f"conv_{user_id}_{asyncio.get_event_loop().time()}",
                "user_id": user_id
            }
            
            yield chunk_data
            await asyncio.sleep(0.02)  # Simulate streaming delay
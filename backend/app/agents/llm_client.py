"""LangChain-powered Gemini structured-output client with honest mode reporting.

Uses:
- `langchain_google_genai.ChatGoogleGenerativeAI` when live Gemini is enabled
- `langchain_core.prompts.ChatPromptTemplate` for typed prompt templates
- `langchain_core.output_parsers.JsonOutputParser` / `.with_structured_output()`
  for validated structured agent outputs

Never fabricates live LLM responses: returns None when disabled or on error so
agents transparently fall back to the deterministic engine and record
`engine_mode='deterministic_engine'`.
"""

from typing import Any, Optional, Type

from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class GeminiClient:
    """LangChain LCEL wrapper around Google Gemini with deterministic fallback."""

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def is_live_enabled(self) -> bool:
        return bool(self.settings.ENABLE_LIVE_GEMINI and self.settings.effective_gemini_key)

    @property
    def mode(self) -> str:
        return "live_gemini" if self.is_live_enabled else "deterministic_engine"

    @property
    def framework(self) -> str:
        return "langchain"

    def get_chat_model(self, temperature: float = 0.1, json_mode: bool = True) -> Optional[ChatGoogleGenerativeAI]:
        """Instantiate a LangChain `ChatGoogleGenerativeAI` model when enabled."""
        if not self.is_live_enabled:
            return None
        kwargs: dict[str, Any] = {
            "model": self.settings.GEMINI_MODEL,
            "google_api_key": self.settings.effective_gemini_key,
            "temperature": temperature,
        }
        if json_mode:
            kwargs["model_kwargs"] = {"response_mime_type": "application/json"}
        return ChatGoogleGenerativeAI(**kwargs)

    def build_json_chain(
        self,
        system_prompt: str,
        user_prompt: str,
        llm: Optional[Runnable] = None,
    ) -> Runnable:
        """Compose a reusable LangChain LCEL chain: Prompt -> Model -> JsonOutputParser."""
        prompt = ChatPromptTemplate.from_messages([
            ("system", "{system_prompt}"),
            ("human", "{user_prompt}"),
        ])
        model = llm if llm is not None else self.get_chat_model(temperature=0.1, json_mode=True)
        if model is None:
            raise RuntimeError("Live Gemini model is disabled or missing API key.")
        return prompt | model | JsonOutputParser()

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        timeout: float = 12.0,
    ) -> Optional[dict[str, Any]]:
        """Invoke the LangChain Gemini LCEL chain and return parsed JSON.

        Returns None when disabled or on failure so callers fall back cleanly
        to the deterministic engine with honest `engine_mode` attribution.
        """
        if not self.is_live_enabled:
            return None
        try:
            chain = self.build_json_chain(system_prompt, user_prompt)
            result = chain.invoke(
                {"system_prompt": system_prompt, "user_prompt": user_prompt},
                config={"run_name": "opsnexa_gemini_json", "tags": ["opsnexa", "langchain", "gemini"]},
            )
            return result if isinstance(result, dict) else None
        except Exception as exc:
            logger.warning(f"LangChain Gemini invocation failed, falling back to deterministic engine: {exc}")
            return None

    def generate_structured(
        self,
        schema: Type[BaseModel],
        system_prompt: str,
        user_prompt: str,
    ) -> Optional[BaseModel]:
        """Invoke Gemini via LangChain `.with_structured_output(schema)`."""
        model = self.get_chat_model(temperature=0.1, json_mode=False)
        if model is None:
            return None
        try:
            prompt = ChatPromptTemplate.from_messages([
                ("system", "{system_prompt}"),
                ("human", "{user_prompt}"),
            ])
            chain = prompt | model.with_structured_output(schema)
            return chain.invoke(
                {"system_prompt": system_prompt, "user_prompt": user_prompt},
                config={"run_name": f"opsnexa_structured_{schema.__name__}", "tags": ["opsnexa", "langchain"]},
            )
        except Exception as exc:
            logger.warning(f"LangChain structured output failed for {schema.__name__}: {exc}")
            return None


gemini_client = GeminiClient()

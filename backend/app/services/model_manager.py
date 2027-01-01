
from app.services.base_model import BaseModelProvider, ModelResponse


class ModelManager:

    def __init__(self):
        self.providers: dict[str, BaseModelProvider] = {}

    def register_provider(
        self,
        name: str,
        provider: BaseModelProvider
    ):
        self.providers[name] = provider

    async def generate(
        self,
        provider_name: str,
        prompt: str
    ) -> ModelResponse:

        provider = self.providers.get(provider_name)

        if provider is None:
            raise ValueError(
                f"Provider '{provider_name}' is not registered"
            )

        return await provider.generate(prompt)

    def list_providers(self) -> list[str]:
        return list(self.providers.keys())

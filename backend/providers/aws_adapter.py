from .base import RecipeProvider

class BedrockStrandsAdapter(RecipeProvider):
    """Future extension boundary; intentionally not activated."""
    def extract(self, transcript, observations, metadata):
        raise NotImplementedError("Configure and test Bedrock and Strands before enabling this adapter.")

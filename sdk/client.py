import httpx
import time
from tenacity import retry, stop_after_attempt, wait_exponential
import jwt

class InferenceClient:
    """
    Python SDK for the Production Inference Service.
    Handles authentication, retries, and provides simple predict/health methods.
    """
    def __init__(self, base_url: str, token: str = None):
        """
        Args:
            base_url (str): Base URL of the inference service.
            token (str, optional): JWT token for authentication.
        """
        self.base_url = base_url.rstrip("/")
        self.token = token
        self._client = httpx.Client(timeout=10)

    def set_token(self, token: str):
        """Set or update the JWT token."""
        self.token = token

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=0.5, max=4))
    def predict(self, payload: dict) -> dict:
        """
        Send a prediction request.
        Args:
            payload (dict): The input data for prediction.
        Returns:
            dict: The prediction result.
        Raises:
            httpx.HTTPStatusError: If the request fails after retries.
        """
        url = f"{self.base_url}/predict"
        try:
            r = self._client.post(url, json={"data": payload}, headers=self._headers())
            r.raise_for_status()
            return r.json()
        except Exception as e:
            raise RuntimeError(f"Prediction failed: {e}")

    def health(self) -> dict:
        """
        Check the health of the inference service.
        Returns:
            dict: Health status.
        Raises:
            httpx.HTTPStatusError: If the health check fails.
        """
        r = self._client.get(f"{self.base_url}/health")
        r.raise_for_status()
        return r.json()

# Example usage:
# client = InferenceClient("http://localhost:8000", token="<JWT>")
# print(client.health())
# print(client.predict({"x": 1}))

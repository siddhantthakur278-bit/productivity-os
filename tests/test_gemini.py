import json

import httpx
import pytest
from pydantic import BaseModel

from app.config import Settings
from app.llm import GeminiProvider, LLMGateway, build_gateway


class ClassifySample(BaseModel):
    category: str
    summary: str


def test_gemini_provider_uses_header_and_tracks_cost(db):
    seen_req = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen_req["url"] = str(request.url)
        seen_req["api_key_header"] = request.headers.get("x-goog-api-key")
        body = json.loads(request.content.decode())
        assert body["generationConfig"]["responseMimeType"] == "application/json"
        return httpx.Response(200, json={
            "candidates": [{
                "content": {"parts": [{"text": json.dumps({"category": "interview", "summary": "Round 1 invite"})}]}
            }],
            "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 100},
        })

    cfg = Settings(
        gemini_api_key="AIza_fake_test_key",
        gemini_model="gemini-2.5-flash",
        gemini_input_cost_per_mtok=0.30,
        gemini_output_cost_per_mtok=2.50,
    )
    gw = build_gateway(cfg, transport=httpx.MockTransport(handler))
    assert len(gw.providers) == 1

    with db.session() as s:
        res1 = gw.complete(
            s,
            task="pod1.classify",
            schema=ClassifySample,
            prompt="Classify email",
            input_data={"subject": "Interview invite"},
        )
        assert res1.data == ClassifySample(category="interview", summary="Round 1 invite")
        assert res1.provider == "gemini"
        assert res1.cached is False
        assert res1.cost_usd == pytest.approx(0.00055, abs=1e-6)
        assert "AIza_fake_test_key" not in seen_req["url"]
        assert seen_req["api_key_header"] == "AIza_fake_test_key"

        # Second identical call is served from cache at $0
        res2 = gw.complete(
            s,
            task="pod1.classify",
            schema=ClassifySample,
            prompt="Classify email",
            input_data={"subject": "Interview invite"},
        )
        assert res2.cached is True
        assert res2.cost_usd == 0.0


def test_gemini_error_does_not_leak_key():
    def fail_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": {"message": "forbidden"}})

    prov = GeminiProvider("SECRET_KEY_VALUE", transport=httpx.MockTransport(fail_handler))
    with pytest.raises(RuntimeError, match="HTTP 403") as exc_info:
        prov.complete_json(
            task="t", prompt="p", input_data={}, schema_json={}, max_tokens=100
        )
    assert "SECRET_KEY_VALUE" not in str(exc_info.value)


def test_build_gateway_empty_when_unconfigured():
    gw = build_gateway(Settings(gemini_api_key=""))
    assert isinstance(gw, LLMGateway)
    assert gw.providers == []

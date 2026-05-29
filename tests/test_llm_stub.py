import pytest

from app.llm_client import InMemoryLLMClient, LLMMessage


@pytest.mark.asyncio
async def test_stub_uppercases_last_user_message():
    stub = InMemoryLLMClient()
    response = await stub.call(
        operation="test",
        request_id="req-123",
        messages=[
            LLMMessage(role="system", content="you are helpful"),
            LLMMessage(role="user", content="hello world"),
        ],
    )
    assert response.content == "HELLO WORLD"
    assert stub.call_count == 1


@pytest.mark.asyncio
async def test_stub_increments_call_count():
    stub = InMemoryLLMClient()
    await stub.call(operation="a", request_id="x", messages=[LLMMessage(role="user", content="hi")])
    await stub.call(operation="b", request_id="x", messages=[LLMMessage(role="user", content="hi")])
    assert stub.call_count == 2


@pytest.mark.asyncio
async def test_stub_set_failure_raises():
    stub = InMemoryLLMClient()
    stub.set_failure(ValueError("boom"))
    with pytest.raises(ValueError, match="boom"):
        await stub.call(operation="a", request_id="x", messages=[LLMMessage(role="user", content="hi")])
    assert stub.call_count == 0

from app.agent.prompt_engine import build_direct_prompt, build_general_prompt


def test_build_direct_prompt_includes_question():
    prompt = build_direct_prompt("What is the capital of France?")

    assert "What is the capital of France?" in prompt
    assert "markdown" in prompt.lower()


def test_build_general_prompt_includes_context_and_question():
    prompt = build_general_prompt(context="Paris is the capital of France.", question="What is the capital of France?")

    assert "Paris is the capital of France." in prompt
    assert "What is the capital of France?" in prompt


def test_build_general_prompt_handles_empty_context():
    prompt = build_general_prompt(context="", question="Anything?")

    assert "Anything?" in prompt

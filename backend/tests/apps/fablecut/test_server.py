from doclens.apps.fablecut.server import without_secrets


def test_the_app_never_gets_our_credentials():
    env = {"PATH": "x", "GROQ_API_KEY": "k", "openrouter_api_key": "k", "MY_TOKEN": "t"}
    assert without_secrets(env) == {"PATH": "x"}

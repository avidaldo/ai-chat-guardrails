from pathlib import Path

import main


def test_main_explains_how_to_create_a_missing_env_file(mocker, capsys):
    mocker.patch("main.ENV_FILE", Path("/tmp/nonexistent-ai-chat-guardrails/.env"))
    load_config = mocker.patch("main.load_config")

    main.main()

    output = capsys.readouterr().out
    assert "Missing .env file" in output
    assert ".env.local.example" in output
    assert ".env.remote.example" in output
    load_config.assert_not_called()


def test_main_reports_any_startup_error_with_its_type(mocker, capsys, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("CHAT_MODE=mock\n")
    mocker.patch("main.ENV_FILE", env_file)
    mocker.patch("main.load_config", side_effect=RuntimeError("broken config"))

    main.main()

    output = capsys.readouterr().out
    assert "Could not start the chatbot. RuntimeError: broken config" in output

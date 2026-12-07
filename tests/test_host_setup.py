"""Host registration must preserve settings and expose the same Tactus command."""

import json
import subprocess
from pathlib import Path

import pytest

from tactus import _host_setup as setup
from tactus.cli import main


@pytest.fixture
def environment(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Path, 'home', classmethod(lambda cls: tmp_path))
    monkeypatch.setattr(setup, 'find_spec', lambda name: object())
    monkeypatch.setattr(setup.shutil, 'which', lambda name: f'/bin/{name}')
    interpreter = tmp_path / 'venv with spaces' / 'bin' / 'python'
    interpreter.parent.mkdir(parents=True)
    interpreter.symlink_to('/usr/bin/python3')
    monkeypatch.setattr(setup.sys, 'executable', str(interpreter))
    return tmp_path, str(interpreter)


def fake_cli(monkeypatch, root, host, entry=None, *, failure=None):
    calls = []
    current = entry
    config = root / '.gemini/config/mcp_config.json'

    def save_agy(value):
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(json.dumps({'mcpServers': {'other': {'command': 'other'},
                                                   **({'tactus-mcp': value} if value else {})}}))

    if host == 'agy':
        save_agy(entry)

    def run(args, **kwargs):
        nonlocal current
        calls.append(args)
        if failure:
            raise failure
        if args[2] == 'add':
            command = args.index('--') + 1
            current = {'command': args[command], 'args': args[command + 1:]}
            if host == 'agy':
                save_agy(current)
            return subprocess.CompletedProcess(args, 0, '', '')
        if current is None:
            return subprocess.CompletedProcess(args, 1, '', 'No MCP server named tactus-mcp')
        if host == 'codex':
            data = {'enabled': not current.get('disabled', False),
                    'transport': {'type': 'stdio', **current}}
            for field in ('enabled_tools', 'disabled_tools'):
                if field in current:
                    data[field] = current[field]
            return subprocess.CompletedProcess(args, 0, json.dumps(data), '')
        text = (f"tactus-mcp:\n  Scope: User config\n  Type: stdio\n"
                f"  Command: {current['command']}\n  Args: {' '.join(current['args'])}\n"
                f"  Status: {'Disabled' if current.get('disabled') else 'Connected'}\n")
        return subprocess.CompletedProcess(args, 0, text, '')

    monkeypatch.setattr(setup.subprocess, 'run', run)
    return calls


@pytest.mark.parametrize('host', ['codex', 'claude', 'agy'])
def test_register_check_and_repeat_keep_venv_and_existing_settings(environment, monkeypatch, host):
    root, interpreter = environment
    calls = fake_cli(monkeypatch, root, host)
    original = (root / '.gemini/config/mcp_config.json').read_bytes() if host == 'agy' else None
    assert setup.register(host, check=True)['state'] == 'not_configured'
    assert not any(call[2] == 'add' for call in calls)
    if original:
        assert (root / '.gemini/config/mcp_config.json').read_bytes() == original
    assert setup.register(host, check=False)['state'] == 'configured'
    added = [call for call in calls if call[2] == 'add']
    assert len(added) == 1
    assert added[0][-3:] == [interpreter, '-m', 'tactus.mcp']
    if host == 'claude':
        assert added[0][3:5] == ['--scope', 'user']
    assert setup.register(host, check=False)['state'] == 'configured'
    assert len([call for call in calls if call[2] == 'add']) == 1
    if host == 'agy':
        assert json.loads((root / '.gemini/config/mcp_config.json').read_text())['mcpServers']['other']


@pytest.mark.parametrize('host', ['codex', 'claude', 'agy'])
@pytest.mark.parametrize('check', [True, False])
def test_conflicting_entry_is_never_overwritten(environment, monkeypatch, host, check):
    root, _ = environment
    calls = fake_cli(monkeypatch, root, host, {'command': '/other/python', 'args': ['-m', 'tactus.mcp']})
    assert setup.register(host, check=check)['state'] == 'conflict'
    assert not any(call[2] == 'add' for call in calls)


@pytest.mark.parametrize('host', ['codex', 'claude', 'agy'])
def test_disabled_entry_is_not_reported_as_configured(environment, monkeypatch, host):
    root, interpreter = environment
    calls = fake_cli(monkeypatch, root, host, {'command': interpreter, 'args': ['-m', 'tactus.mcp'],
                                              'disabled': True})
    assert setup.register(host, check=False)['state'] == 'conflict'
    assert not any(call[2] == 'add' for call in calls)


@pytest.mark.parametrize('host,field', [('codex', 'enabled_tools'), ('codex', 'disabled_tools'),
                                        ('agy', 'enabledTools'), ('agy', 'disabledTools')])
def test_filtered_tools_require_inspection(environment, monkeypatch, host, field):
    root, interpreter = environment
    fake_cli(monkeypatch, root, host, {'command': interpreter, 'args': ['-m', 'tactus.mcp'],
                                      field: ['reaper_status']})
    assert setup.register(host, check=True)['state'] == 'conflict'


def test_agy_workspace_conflict_is_not_hidden_by_user_entry(environment, monkeypatch):
    root, interpreter = environment
    calls = fake_cli(monkeypatch, root, 'agy', {'command': interpreter, 'args': ['-m', 'tactus.mcp']})
    workspace = root / '.agents/mcp_config.json'
    workspace.parent.mkdir()
    workspace.write_text(json.dumps({'mcpServers': {'tactus-mcp': {'command': 'other'}}}))
    assert setup.register('agy', check=False)['state'] == 'conflict'
    assert not calls


@pytest.mark.parametrize('raw', ['{bad json', '[]', '{"mcpServers": []}',
                                  '{"mcpServers": {"tactus-mcp": null}}'])
def test_agy_invalid_settings_are_preserved(environment, monkeypatch, raw):
    root, _ = environment
    config = root / '.gemini/config/mcp_config.json'
    config.parent.mkdir(parents=True)
    config.write_text(raw)
    calls = []
    monkeypatch.setattr(setup.subprocess, 'run', lambda *a, **kw: calls.append(a))
    assert setup.register('agy', check=False)['state'] == 'error'
    assert config.read_text() == raw
    assert not calls


@pytest.mark.parametrize('host', ['codex', 'claude', 'agy'])
def test_missing_dependencies_do_not_invoke_host(environment, monkeypatch, host):
    monkeypatch.setattr(setup, 'find_spec', lambda name: None)
    monkeypatch.setattr(setup.subprocess, 'run', lambda *a, **kw: pytest.fail('must not invoke CLI'))
    assert setup.register(host, check=False)['state'] == 'unavailable'
    monkeypatch.setattr(setup, 'find_spec', lambda name: object())
    monkeypatch.setattr(setup.shutil, 'which', lambda name: None)
    assert setup.register(host, check=False)['state'] == 'unavailable'


@pytest.mark.parametrize('failure', [OSError('failed'), subprocess.TimeoutExpired('cli', 20)])
def test_cli_failure_is_reported_without_raising(environment, monkeypatch, failure):
    root, _ = environment
    fake_cli(monkeypatch, root, 'claude', failure=failure)
    assert setup.register('claude', check=False)['state'] == 'error'


@pytest.mark.parametrize('host', ['codex', 'claude', 'agy'])
def test_cli_routes_all_hosts_to_registration(environment, monkeypatch, capsys, host):
    root, _ = environment
    fake_cli(monkeypatch, root, host)
    assert main(['connect', '--host', host, '--check']) == 0
    assert json.loads(capsys.readouterr().out)['host']['state'] == 'not_configured'


@pytest.mark.parametrize('host', ['codex', 'claude'])
def test_inspection_failure_never_triggers_registration(environment, monkeypatch, host):
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args, 1, '', 'Cannot read settings: secret-value')

    monkeypatch.setattr(setup.subprocess, 'run', run)
    result = setup.register(host, check=False)
    assert result['state'] == 'error'
    assert 'secret-value' not in json.dumps(result)
    assert len(calls) == 1
    assert calls[0][2] == 'get'


@pytest.mark.parametrize('host', ['codex', 'claude'])
def test_successful_add_requires_readback(environment, monkeypatch, host):
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        if args[2] == 'add':
            return subprocess.CompletedProcess(args, 0, 'added', '')
        return subprocess.CompletedProcess(args, 1, '', 'No MCP server named tactus-mcp')

    monkeypatch.setattr(setup.subprocess, 'run', run)
    assert setup.register(host, check=False)['state'] == 'error'
    assert [call[2] for call in calls] == ['get', 'add', 'get']


def test_agy_workspace_entry_is_recognized_without_writing_user_settings(environment, monkeypatch):
    root, interpreter = environment
    config = root / '.agents/mcp_config.json'
    config.parent.mkdir()
    config.write_text(json.dumps({'mcpServers': {'tactus-mcp': {'command': interpreter,
                                                              'args': ['-m', 'tactus.mcp']}}}))
    monkeypatch.setattr(setup.subprocess, 'run', lambda *a, **kw: pytest.fail('must not add'))
    assert setup.register('agy', check=False)['state'] == 'configured'
    assert not (root / '.gemini/config/mcp_config.json').exists()


@pytest.mark.parametrize('host,field,expected', [
    ('codex', 'enabled_tools', 'conflict'),
    ('agy', 'enabledTools', 'configured'),
])
def test_empty_allowlist_respects_host_semantics(environment, monkeypatch, host, field, expected):
    root, interpreter = environment
    calls = fake_cli(monkeypatch, root, host, {'command': interpreter,
                                             'args': ['-m', 'tactus.mcp'], field: []})
    assert setup.register(host, check=False)['state'] == expected
    assert not any(call[2] == 'add' for call in calls)

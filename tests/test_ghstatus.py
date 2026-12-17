import importlib.metadata
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from errbot.utils import entry_point_plugins, find_roots

pytest_plugins = ["errbot.backends.test"]


class _EmptyPaginatedList:
    """Simulates PyGithub's PaginatedList, which is truthy even when empty."""

    def __iter__(self):
        return iter(())


class TestPackaging:
    def test_entry_point_registered(self):
        eps = importlib.metadata.entry_points(group="errbot.plugins")
        names = [ep.name for ep in eps]
        assert "ghstatus" in names

        ep = next(ep for ep in eps if ep.name == "ghstatus")
        plugin_cls = ep.load()
        assert plugin_cls.__name__ == "GHStatus"

    def test_entry_point_discovers_plug_file(self):
        paths = entry_point_plugins("errbot.plugins")
        plug_files = [Path(p) / "ghstatus.plug" for p in paths if (Path(p) / "ghstatus.plug").exists()]
        assert plug_files, "Expected ghstatus.plug to be discoverable via errbot.plugins entry point"

    def test_repo_root_discovers_plug_file(self):
        repo_root = Path(__file__).resolve().parent.parent
        roots = find_roots(str(repo_root))
        expected = str(repo_root / "src" / "ghstatus")
        assert expected in roots


class TestGHStatusCommands:
    def _plugin_and_module(self, testbot):
        plugin = testbot.bot.plugin_manager.plugins["GHStatus"]
        return plugin, sys.modules[plugin.__class__.__module__]

    def _configure_plugin(self, testbot, repo_full_name="errbotio/err-ghstatus"):
        plugin, mod = self._plugin_and_module(testbot)
        mock_repo = MagicMock()
        mock_repo.full_name = repo_full_name
        mock_gh = MagicMock()
        mock_gh.get_repo.return_value = mock_repo
        mock_token = MagicMock(name="auth_token")

        with (
            patch.object(mod.Auth, "Token", return_value=mock_token) as mock_auth_token,
            patch.object(mod, "Github", return_value=mock_gh) as mock_github_cls,
        ):
            testbot.push_message(
                f"!plugin config GHStatus {{'github-token': 'test-token', 'repo': '{repo_full_name}'}}"
            )
            response = testbot.pop_message()

        assert "Plugin configuration done." in response
        mock_auth_token.assert_called_once_with("test-token")
        mock_github_cls.assert_called_once_with(auth=mock_token)
        mock_gh.get_repo.assert_called_once_with(repo_full_name)
        assert plugin.is_activated
        return plugin, mock_gh, mock_repo

    def test_plugin_loads_unconfigured_and_activates_when_configured(self, testbot):
        plugin, _ = self._plugin_and_module(testbot)
        assert not plugin.is_activated

        testbot.push_message("!status plugins")
        status_before = testbot.pop_message()
        assert "GHStatus" in status_before

        plugin, mock_gh, _ = self._configure_plugin(testbot)

        testbot.push_message("!status plugins")
        status_after = testbot.pop_message()
        assert "GHStatus" in status_after

        testbot.bot.plugin_manager.deactivate_plugin("GHStatus")
        mock_gh.close.assert_called_once()
        assert not plugin.is_activated

    def test_activate_closes_client_when_get_repo_fails(self, testbot):
        plugin, mod = self._plugin_and_module(testbot)
        mock_gh = MagicMock()
        mock_gh.get_repo.side_effect = RuntimeError("bad credentials")
        plugin.configure({"github-token": "bad-token", "repo": "errbotio/err-ghstatus"})

        with patch.object(mod, "Github", return_value=mock_gh):
            with pytest.raises(RuntimeError, match="bad credentials"):
                plugin.activate()

        mock_gh.close.assert_called_once()
        assert not plugin.is_activated

    def test_gh_users_empty(self, testbot):
        self._configure_plugin(testbot)

        testbot.push_message("!gh users")
        assert "no user configured yet" in testbot.pop_message()

    def test_gh_users_add_list_and_rm(self, testbot):
        self._configure_plugin(testbot)

        testbot.push_message("!gh users add @alice alice-gh")
        assert "@alice ▶ alice-gh configured." in testbot.pop_message()

        testbot.push_message("!gh users")
        listing = testbot.pop_message()
        assert "Configured users" in listing
        assert "@alice ▶ alice-gh" in listing

        testbot.push_message("!gh users rm @alice")
        assert "@alice removed." in testbot.pop_message()

        testbot.push_message("!gh users rm @alice")
        assert "@alice user is unknown." in testbot.pop_message()

    def test_gh_users_add_invalid_user(self, testbot):
        plugin, _, _ = self._configure_plugin(testbot)

        with patch.object(plugin, "build_identifier", side_effect=ValueError("invalid")):
            testbot.push_message("!gh users add @baduser bad-gh")
            response = testbot.pop_message()

        assert f"@baduser is not a valid {plugin.mode} user." in response

    def test_gh_prs_for_explicit_user(self, testbot):
        _, _, mock_repo = self._configure_plugin(testbot)
        testbot.push_message("!gh users add @alice alice-gh")
        testbot.pop_message()

        pr_item = SimpleNamespace(
            number=42,
            html_url="https://github.com/errbotio/err-ghstatus/pull/42",
            title="Modernize plugin",
            pull_request={"url": "https://api.github.com/repos/errbotio/err-ghstatus/pulls/42"},
        )
        issue_item = SimpleNamespace(
            number=7,
            html_url="https://github.com/errbotio/err-ghstatus/issues/7",
            title="Not a PR",
            pull_request=None,
        )
        mock_repo.get_issues.return_value = [issue_item, pr_item]

        testbot.push_message("!gh prs @alice")
        response = testbot.pop_message()

        mock_repo.get_issues.assert_called_once_with(creator="alice-gh")
        assert "PRs currently opened by @alice" in response
        assert "42" in response
        assert "Modernize plugin" in response
        assert "Not a PR" not in response

    def test_gh_prs_for_default_sender(self, testbot):
        _, _, mock_repo = self._configure_plugin(testbot)
        sender_id = str(testbot.bot.sender.aclattr)
        testbot.push_message(f"!gh users add {sender_id} sender-gh")
        testbot.pop_message()

        pr_item = SimpleNamespace(
            number=10,
            html_url="https://github.com/errbotio/err-ghstatus/pull/10",
            title="My own PR",
            pull_request={"url": "https://api.github.com/repos/errbotio/err-ghstatus/pulls/10"},
        )
        mock_repo.get_issues.return_value = [pr_item]

        testbot.push_message("!gh prs")
        response = testbot.pop_message()

        mock_repo.get_issues.assert_called_once_with(creator="sender-gh")
        assert "My own PR" in response

    def test_gh_prs_no_prs_found(self, testbot):
        _, _, mock_repo = self._configure_plugin(testbot)
        testbot.push_message("!gh users add @alice alice-gh")
        testbot.pop_message()
        mock_repo.get_issues.return_value = []

        testbot.push_message("!gh prs @alice")
        assert "No PRs found." in testbot.pop_message()

    def test_gh_prs_unknown_and_invalid_user(self, testbot):
        plugin, _, _ = self._configure_plugin(testbot)

        testbot.push_message("!gh prs @unknown")
        assert "@unknown user is unknown. Use !gh users add." in testbot.pop_message()

        with patch.object(plugin, "build_identifier", side_effect=ValueError("invalid")):
            testbot.push_message("!gh prs @baduser")
            assert f"@baduser is not a valid {plugin.mode} user." in testbot.pop_message()

    def test_gh_reviews_for_explicit_user_and_sender(self, testbot):
        _, mock_gh, _ = self._configure_plugin(testbot)
        testbot.push_message("!gh users add @bob bob-gh")
        testbot.pop_message()

        pr_item = SimpleNamespace(
            number=99,
            html_url="https://github.com/errbotio/err-ghstatus/pull/99",
            title="Review requested PR",
        )
        mock_gh.search_issues.return_value = [pr_item]

        testbot.push_message("!gh reviews @bob")
        response = testbot.pop_message()

        mock_gh.search_issues.assert_called_once_with(
            "state:open type:pr review-requested:bob-gh involves:bob-gh repo:errbotio/err-ghstatus"
        )
        assert "PRs open for review for @bob" in response
        assert "99" in response
        assert "Review requested PR" in response

        sender_id = str(testbot.bot.sender.aclattr)
        testbot.push_message(f"!gh users add {sender_id} sender-gh")
        testbot.pop_message()
        mock_gh.search_issues.reset_mock()
        mock_gh.search_issues.return_value = [pr_item]

        testbot.push_message("!gh reviews")
        response = testbot.pop_message()
        mock_gh.search_issues.assert_called_once_with(
            "state:open type:pr review-requested:sender-gh involves:sender-gh repo:errbotio/err-ghstatus"
        )
        assert "Review requested PR" in response

    def test_gh_reviews_empty_paginated_list(self, testbot):
        _, mock_gh, _ = self._configure_plugin(testbot)
        testbot.push_message("!gh users add @bob bob-gh")
        testbot.pop_message()
        mock_gh.search_issues.return_value = _EmptyPaginatedList()

        testbot.push_message("!gh reviews @bob")
        assert "No PRs found." in testbot.pop_message()

    def test_gh_reviews_unknown_and_invalid_user(self, testbot):
        plugin, _, _ = self._configure_plugin(testbot)

        testbot.push_message("!gh reviews @unknown")
        assert "@unknown user is unknown. Use !gh users add." in testbot.pop_message()

        with patch.object(plugin, "build_identifier", side_effect=ValueError("invalid")):
            testbot.push_message("!gh reviews @baduser")
            assert f"@baduser is not a valid {plugin.mode} user." in testbot.pop_message()

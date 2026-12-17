#    Copyright 2018 Argo AI, LLC.
#
#    Licensed under the Apache License, Version 2.0 (the "License");
#    you may not use this file except in compliance with the License.
#    You may obtain a copy of the License at
#
#        http://www.apache.org/licenses/LICENSE-2.0
#
#    Unless required by applicable law or agreed to in writing, software
#    distributed under the License is distributed on an "AS IS" BASIS,
#    WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#    See the License for the specific language governing permissions and
#    limitations under the License.

from errbot import BotPlugin, arg_botcmd, botcmd
from github import Auth, Github

USERS = "users"


class GHStatus(BotPlugin):
    """
    This plugin allows you to query GitHub for state on developers.
    """

    def get_configuration_template(self) -> dict[str, str]:
        """
        Get configuration template for this plugin.
        It works by mapping users on chat to GitHub users.
        """
        return {"github-token": "CHANGE_ME", "repo": "owner/repo"}

    def check_id(self, usr: str) -> bool:
        try:
            self.build_identifier(usr)
        except Exception:
            return False
        return True

    def activate(self) -> None:
        if not self.config:
            self.log.info("GHStatus is not configured. Use !plugin config GHStatus to configure it.")
            return

        gh = Github(auth=Auth.Token(self.config["github-token"]))
        try:
            repo = gh.get_repo(self.config["repo"])
        except Exception:
            gh.close()
            raise

        self.gh = gh
        self.repo = repo
        self.USERS = USERS  # easier to use for external dependencies.

        super().activate()

        if USERS not in self:
            self[USERS] = {}

    def deactivate(self) -> None:
        gh = getattr(self, "gh", None)
        if gh is not None:
            gh.close()
            self.gh = None
        self.repo = None
        super().deactivate()

    @botcmd
    def gh_users(self, msg, _) -> str:
        """List currently configured users."""
        if not self[USERS]:
            return " -> no user configured yet, use !gh users add"
        lines = ["__Configured users__"]
        for chat_usr, gh_usr in self[USERS].items():
            lines.append(f"- {chat_usr} ▶ {gh_usr}")
        return "\n".join(lines) + "\n"

    @arg_botcmd("gh_usr")
    @arg_botcmd("chat_usr")
    def gh_users_add(self, _, chat_usr: str, gh_usr: str) -> str:
        """Add a user mapping from chat user to GitHub user."""
        if not self.check_id(chat_usr):
            return f"{chat_usr} is not a valid {self.mode} user."

        with self.mutable(USERS) as users:
            users[chat_usr] = gh_usr
        return f"{chat_usr} ▶ {gh_usr} configured."

    @arg_botcmd("chat_usr")
    def gh_users_rm(self, _, chat_usr: str) -> str:
        """Remove a user mapping."""
        with self.mutable(USERS) as users:
            if chat_usr not in users:
                return f"{chat_usr} user is unknown."
            del users[chat_usr]
        return f"{chat_usr} removed."

    @botcmd
    def gh_prs(self, msg, chat_usr: str) -> str:
        """List PRs opened by your user or the one specified as an argument."""
        chat_usr = chat_usr.strip() if chat_usr else str(msg.frm.aclattr)

        if not self.check_id(chat_usr):
            return f"{chat_usr} is not a valid {self.mode} user."

        users = self[USERS]
        if chat_usr not in users:
            return f"{chat_usr} user is unknown. Use !gh users add."
        gh_user = users[chat_usr]
        prs = [issue for issue in self.repo.get_issues(creator=gh_user) if issue.pull_request]
        if not prs:
            return "No PRs found."
        lines = [f"__PRs currently opened by {chat_usr}__", ""]
        for pr in prs:
            lines.append(f"- [{pr.number}]({pr.html_url}) {pr.title}")
        return "\n".join(lines) + "\n"

    @botcmd
    def gh_reviews(self, msg, chat_usr: str) -> str:
        """List the PRs you are specifically named as reviewer on or specify a chat user."""
        chat_usr = chat_usr.strip() if chat_usr else str(msg.frm.aclattr)

        if not self.check_id(chat_usr):
            return f"{chat_usr} is not a valid {self.mode} user."

        users = self[USERS]
        if chat_usr not in users:
            return f"{chat_usr} user is unknown. Use !gh users add."
        gh_user = users[chat_usr]

        # Adding review-requested AND involves is a trick to only get PRs you are explicitly asked to review.
        # Otherwise you will get any group you belong to.
        prs = list(
            self.gh.search_issues(
                f"state:open type:pr review-requested:{gh_user} involves:{gh_user} repo:{self.repo.full_name}"
            )
        )

        if not prs:
            return "No PRs found."
        lines = [f"__PRs open for review for {chat_usr}__", ""]
        for pr in prs:
            lines.append(f"- [{pr.number}]({pr.html_url}) {pr.title}")
        return "\n".join(lines) + "\n"

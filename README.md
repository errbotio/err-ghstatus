err-ghstatus
============

*This is a plugin for [errbot](https://errbot.io/)
to map chat users to GitHub users and query their pull request status.*


Installation
------------

### Using Errbot's `!repos install`

Execute `!repos install errbotio/err-ghstatus`.

Dependencies can be installed using `pip install -r requirements.txt` on the command line
or automatically by the bot by setting `AUTOINSTALL_DEPS = True` in your `config.py`.

### Using `pip` (entry point package)

```bash
pip install git+https://github.com/errbotio/err-ghstatus.git
```

Errbot will automatically discover the plugin via the `errbot.plugins` entry point.


Configuration
-------------

1. Generate a GitHub [personal access token](https://github.com/settings/tokens) with access to the target repository.

2. Talking to Errbot privately as a bot administrator, configure the plugin with your token and target repository:

```text
!plugin config GHStatus {'github-token': 'your-github-token', 'repo': 'owner/repo'}
```


Usage
-----

Execute `!help GHStatus` to get an overview of available commands.

### Examples

Link chat users to GitHub usernames (using the identifier format expected by your chat backend, e.g. `@user` on Slack):

```text
!gh users add @alice alice-gh
!gh users
!gh users rm @alice
```

Query open pull requests and pending reviews:

```text
!gh prs
!gh prs @alice
!gh reviews
!gh reviews @alice
```


Testing & Development
---------------------

Requires Python 3.12 or newer.

1. Create a virtual environment and install the plugin with development dependencies:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install ".[dev]"
   ```

2. Run the test suite:

   ```bash
   pytest -v
   ```

3. Run linting, import sorting, and formatting checks (or install the git pre-commit hook):

   ```bash
   ruff check .
   ruff format --check .
   ```

   To run checks automatically before every commit:

   ```bash
   pre-commit install
   pre-commit run --all-files
   ```

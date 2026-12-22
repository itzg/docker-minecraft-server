# Contributing Guidelines

Thank you for taking the time to contribute! This document provides guidelines for contributing to this project, including setup instructions, pull request title conventions, and PR requirements.

## Pull Request & Commit Title Conventions

To keep release notes clear and manageable, please follow these title guidelines:

- **No Type Prefixes:** Do NOT prefix PR or commit titles with types like `fix:`, `feat:`, or `chore:` (labels are used to track pull request types).
- **Functional Area Prefixes:** If a change applies to a specific functional area, prefix the title with its short identifier (e.g., `cf:` for CurseForge capabilities).
    - **Good:** `cf: add support for custom API key parameters`
    - **Good:** `modrinth: improve cache invalidation handling`
    - **Avoid:** `fix: fix broken CurseForge endpoint`

## AI/LLM-Assisted Contributions and Review Expectations

I am the sole maintainer of this project, so my review time is limited. Accountability for any contribution rests with the human author, not with an AI tool. You are welcome to use LLMs to help write or analyze code, provided you follow these expectations:

* **Surface questions and trade-offs first:** If you have open questions for me, design uncertainties, or alternative approaches worth considering, list them clearly at the very top of your PR description or issue comment. Keep any trade-offs brief and scannable so I can respond without digging through a long wall of text.
* **Self-review before submitting:** You must review all code, commit messages, documentation, and issue comments yourself before asking for a review. You should be able to explain every line of code changed.
* **Match project standards:** Ensure your changes follow the existing code style, structure, and conventions in this repository.
* **Prefer `mc-image-helper` for complex logic:** This project started primarily with Bash scripts, but moderate or more complex logic should be implemented in [`mc-image-helper`](https://github.com/itzg/mc-image-helper). Its feature changes will be released there first, after which this image can integrate the feature. Consider this image the integration and distribution layer, not the place for complex logic.
* **Write a concise summary by hand:** Start your PR description with a short summary of *what* changed and *why*. Avoid uncurated, overly verbose LLM-generated descriptions.
* **AI attribution:** Use an `Assisted-by: <tool>` trailer for AI-assisted commits. Do not list AI tools as co-authors.
* **Mark rough drafts clearly:** If you are stuck or want early feedback, mark the PR as a draft and state clearly where you need input.

Contributions that appear to be unreviewed LLM output or do not meet these expectations may be closed without review.

## Development & Documentation Resources

For detailed instructions on developing, testing, and updating documentation, refer to the documentation guides:

- **Developing and Testing Changes:** Refer to [Development Guidelines](https://docker-minecraft-server.readthedocs.io/en/latest/misc/contributing/development/) for details on local environment setup, adding server types, using development copies of tools, and running test containers.
- **Documentation Changes:** Refer to [Contributing Documentation](https://docker-minecraft-server.readthedocs.io/en/latest/misc/contributing/docs/) for details on contributing site documentation updates.

## Submitting a Pull Request

- **Check Existing Issues:** Make sure there isn't already an open issue or active PR covering the same topic.
- **Format Titles:** Confirm the PR title matches the prefix rules (`cf:`, `modrinth:`, etc.) without type prefixes (`fix:`, `feat:`).
- **Fill Out description:** Provide context, explain testing performed, and add any required AI disclaimers.
- **CI Status:** Ensure all GitHub Actions / continuous integration checks pass.
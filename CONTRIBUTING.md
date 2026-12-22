# Contributing Guidelines

Thank you for taking the time to contribute! This document provides guidelines for contributing to this project, including setup instructions, pull request title conventions, and PR requirements.

## Pull Request & Commit Title Conventions

To keep release notes clear and manageable, please follow these title guidelines:

- **No Type Prefixes:** Do NOT prefix PR or commit titles with types like `fix:`, `feat:`, or `chore:` (labels are used to track pull request types).
- **Functional Area Prefixes:** If a change applies to a specific functional area, prefix the title with its short identifier (e.g., `cf:` for CurseForge capabilities).
    - **Good:** `cf: add support for custom API key parameters`
    - **Good:** `modrinth: improve cache invalidation handling`
    - **Avoid:** `fix: fix broken CurseForge endpoint`

## AI Assistance Disclosure

If an AI assistant (such as ChatGPT, GitHub Copilot, Claude, or Codex) was used to write, refactor, or review any portion of a contribution, include a disclaimer at the end of the Pull Request description using the following format:

> **AI assistance:** [AI tool/model] helped prepare and review this [brief description of change]. I reviewed the complete diff and validation evidence and take responsibility for the contribution.

> [!IMPORTANT]
> Make sure you have actually reviewed and validated the changes implemented by the AI assistant.
> You may be contacted later to help resolve any issues or concerns related to the contributed changes.

Example:

> AI assistance: OpenAI Codex helped prepare and review this narrow deletion. I reviewed the complete diff and validation evidence and take responsibility for the contribution.

## Development & Documentation Resources

For detailed instructions on developing, testing, and updating documentation, refer to the documentation guides:

- **Developing and Testing Changes:** Refer to [Development Guidelines](https://docker-minecraft-server.readthedocs.io/en/latest/misc/contributing/development/) for details on local environment setup, adding server types, using development copies of tools, and running test containers.
- **Documentation Changes:** Refer to [Contributing Documentation](https://docker-minecraft-server.readthedocs.io/en/latest/misc/contributing/docs/) for details on contributing site documentation updates.

## Submitting a Pull Request

- **Check Existing Issues:** Make sure there isn't already an open issue or active PR covering the same topic.
- **Format Titles:** Confirm the PR title matches the prefix rules (`cf:`, `modrinth:`, etc.) without type prefixes (`fix:`, `feat:`).
- **Fill Out description:** Provide context, explain testing performed, and add any required AI disclaimers.
- **CI Status:** Ensure all GitHub Actions / continuous integration checks pass.
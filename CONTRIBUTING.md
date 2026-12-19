## AI/LLM-Assisted Contributions and Review Expectations

I am the sole maintainer of this project, so my review time is limited. Accountability for any contribution rests with the human author, not with an AI tool. You are welcome to use LLMs to help write or analyze code, provided you follow these expectations:

* **Surface questions and trade-offs first:** If you have open questions for me, design uncertainties, or alternative approaches worth considering, list them clearly at the very top of your PR description or issue comment. Keep any trade-offs brief and scannable so I can respond without digging through a long wall of text.
* **Self-review before submitting:** You must review all code, commit messages, documentation, and issue comments yourself before asking for a review. You should be able to explain every line of code changed.
* **Match project standards:** Ensure your changes follow the existing code style, structure, and conventions in this repository.
* **Prefer `mc-image-helper` for complex logic:** This project started primarily with Bash scripts, but moderate or more complex logic should be implemented in [`mc-image-helper`](https://github.com/itzg/mc-image-helper). Its feature changes will be released there first, after which this image can integrate the feature. Consider this image the integration and distribution layer, not the place for complex logic.
* **Write a concise summary by hand:** Start your PR description with a short summary of *what* changed and *why*. Avoid uncurated, overly verbose LLM-generated descriptions.
* **No AI co-authors:** Do not list AI tools as co-authors in commits.
* **Mark rough drafts clearly:** If you are stuck or want early feedback, mark the PR as a draft and state clearly where you need input.

Contributions that appear to be unreviewed LLM output or do not meet these expectations may be closed without review.
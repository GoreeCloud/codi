# Working on Codi

- Run `cargo build --release && tests/run.sh` before every commit. All checks must pass.
- Every rule of the language stands in `docs/REFERENCE.md`, with an example that works and one that is refused. Change a rule there in the same pull request, also in the grammar. The number of a rule is never used again for something else. Larger tests go to `tests/language.codi`, and rejected programs to `tests/fail/`.
- Error messages say what is wrong in plain words, then how to fix it. Each has a number in `docs/MESSAGES.md`, with an example of what is refused and what works. A number is never used again for something else.
- Do not add dependencies without recording license and reason in the pull request.
- A version that is published never changes. After `release/publish.sh` has published one, the next change takes a new number in `Cargo.toml`.
- Never describe a planned feature as implemented. Update `docs/` in the same pull request.

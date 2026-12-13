# Narwal integration releases

Deliver completed integration fixes, including the companion diagnostic tools, as GitHub releases so users can receive them through Home Assistant Marketplace or HACS.

- Verify the fix and commit only the intended changes. For every release, update `custom_components/narwal_r/manifest.json` and add matching notes to `CHANGELOG.md`.
- Push the final release commit to the default branch, tag that commit as `v<version>`, and publish a stable, non-draft GitHub Release using the matching changelog entry.
- Read back the release, its tag target, the manifest version, and the published notes. Report the Marketplace client's installed or visible version only when it has been observed. Users who added the repository from a link receive updates through the GitHub connection.

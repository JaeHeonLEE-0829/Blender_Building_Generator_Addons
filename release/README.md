# Releases

`release/VERSION` is the single repository release-version marker used by the packaging script and GitHub release workflow.

To prepare a future release:

1. update `src/building_creator/__init__.py` version;
2. update `release/VERSION`;
3. add matching `release/vX.Y.Z.md` notes;
4. push to `main`.

The release workflow checks the release version, packages the add-on, writes SHA-256 checksums, and creates the GitHub Release. It does not impose repository/schema/Golden/unit gates. Editing the workflow alone does not publish a release.

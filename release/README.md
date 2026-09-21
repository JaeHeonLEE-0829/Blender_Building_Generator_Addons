# Releases

`release/VERSION` is the single repository release-version marker used by the packaging script and GitHub release workflow.

To prepare a future release:

1. update `src/building_creator/__init__.py` version;
2. update `release/VERSION`;
3. add matching `release/vX.Y.Z.md` notes;
4. push to `main`.

The release workflow verifies repository/schema/golden/unit checks, creates the deterministic add-on ZIP, writes SHA-256 checksums, and creates the GitHub Release.

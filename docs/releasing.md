# Releasing

| What | Form |
|---|---|
| Release branch | `mcpp/<upstream version>`: the upstream tag plus one commit per release |
| Release tag | `v<upstream version>-mcpp<N>`, never moved; a re-release is N+1 |
| Release archive | `openssl-<upstream version>-mcpp<N>.tar.gz`, also on the GitCode mirror `mcpp-res/openssl` |

## Steps

1. Run the **Build** and **macOS** workflows for the upstream version
   (`workflow_dispatch`, input `versions`). When both are green, download the
   artifacts `overlay` and `asset` of the Build run; they hold `<version>/` and
   `openssl-<version>-mcpp.tar.gz` with its `<version>.tar.sha256`.
2. In a clone that has the upstream tag, commit the overlay as `mcpp/<version>`:

   ```
   python -I mcpp/tools/mcppossl.py branch --version <v> --repo <clone> --overlay <overlay>/<v> --worktree <dir>
   ```

   It refuses anything rule I1 does not allow. For a later release of a line it commits
   on the branch, first removing what the previous release added.
3. Pack the worktree and compare the printed uncompressed-tar sha256 with the
   artifact's `<version>.tar.sha256`. Equal means the branch is exactly what the workflow tested:

   ```
   python -I mcpp/tools/mcppossl.py pack --tree <worktree> --out <archive>
   ```

4. Push the branch, tag `v<version>-mcpp<N>`, create the release with the archive and
   its `.sha256`, mirror it to GitCode, and register it in the index.
5. Update the version table in `README.md`.

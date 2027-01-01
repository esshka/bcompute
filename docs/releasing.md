# Releasing bcompute

A release is a Git tag on `main`. Blood has no package registry. The four packages in `pkg/` share one version.

## Pick the version

While the major version is 0, a breaking change raises the minor number (0.1.0 → 0.2.0). Everything else raises the patch number (0.1.0 → 0.1.1). Renaming or removing a public name, or changing its parameters, is breaking.

## Make the release

The steps use 0.1.1 as the new version.

1. Set `version: "0.1.1"` in every `pkg/*/package.blood`.
2. Add a `## [0.1.1] - YYYY-MM-DD` section to [CHANGELOG.md](../CHANGELOG.md). Mark breaking changes with **Breaking**. Keep each entry on one line, because GitHub shows line breaks in release notes.
3. Replace the old version in the install commands of the [README](../README.md#use-the-packages).
4. Run the checks. `release-check` fails if a package version or the changelog section does not match the tag.

   ```sh
   make check
   make compare
   blood test pkg/mpm-gpu/material_tests.blood pkg/mpm-gpu/live_tests.blood --release
   make release-check TAG=v0.1.1
   ```

5. Commit and push to `main`.
6. Tag that commit and push the tag.

   ```sh
   git tag -a v0.1.1 -m "bcompute 0.1.1"
   git push origin v0.1.1
   ```

7. Create the GitHub release. This takes its notes from the changelog section.

   ```sh
   awk '/^## \[/ { on = index($0, "[0.1.1]") } on && !/^## /' CHANGELOG.md |
     gh release create v0.1.1 --verify-tag --title "bcompute 0.1.1" --notes-file -
   ```

Never move a published tag. Fix a mistake with the next patch version.

## Update bphysics

[bphysics](https://github.com/esshka/bphysics) takes bcompute and mpm from here as a submodule. After the tag is on GitHub, [move its submodule](https://github.com/esshka/bphysics/blob/main/docs/releasing.md#update-bcompute) to it.

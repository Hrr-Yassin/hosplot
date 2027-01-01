# Packaging and releases

## RPM packages

The specification is [packaging/hosplot.spec](../packaging/hosplot.spec). It builds two packages:

| Package | Contents |
| --- | --- |
| `hosplot` | Command line, system services, Polkit and firewalld definitions |
| `gnome-shell-extension-hosplot` | The extension, for all users |

Packages are built from the last commit, not from uncommitted files:

```bash
sudo dnf install rpm-build 'dnf-command(builddep)'
sudo dnf builddep packaging/hosplot.spec
make rpm        # or: make srpm
sudo dnf install ./dist/noarch/*.rpm
```

Remove a source installation first with `sudo make uninstall`, because its files in `/etc` and
`/usr/local` take precedence over the packaged ones.

## COPR

COPR can build directly from GitHub through [.copr/Makefile](../.copr/Makefile). The repository has to be
public; otherwise upload the result of `make srpm`.

1. Sign in to <https://copr.fedorainfracloud.org> with a Fedora account and create a project named
   `hosplot` with the Fedora releases you want to support. GNOME 50 or later is needed for the extension.
2. Add a package with the source type *SCM*: clone URL `https://github.com/Hrr-Yassin/fedora-hosplot.git`,
   subdirectory empty, spec file `packaging/hosplot.spec`, build method **make srpm**.
3. Start a build. Optionally enable automatic rebuilds with the GitHub webhook that COPR displays.

Users then install it with:

```bash
sudo dnf copr enable YOUR_FEDORA_NAME/hosplot
sudo dnf install hosplot gnome-shell-extension-hosplot
```

## extensions.gnome.org

`make extension` creates `dist/hosplot@hrr-yassin.github.io.shell-extension.zip` for
<https://extensions.gnome.org/upload/>. Publish the system package first: reviewers and users need the
service for the extension to be useful. Check the
[review guidelines](https://gjs.guide/extensions/review-guidelines/review-guidelines.html), and be ready to
explain the code to the reviewer.

## Releasing a version

1. Update `VERSION` in `backend/hosplot`, `Version` and `%changelog` in the spec file, and `CHANGELOG.md`.
   `make check` verifies that they agree.
2. Run all tests listed in the README, and try the hotspot with a real phone.
3. Commit, and create the tag `vX.Y.Z`.

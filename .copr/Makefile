# COPR runs this as root in a clean chroot: make -f .copr/Makefile srpm outdir=... spec=...
.PHONY: srpm
srpm:
	command -v git >/dev/null && command -v make >/dev/null || dnf -y install git-core make
	git config --global --add safe.directory '$(CURDIR)'
	$(MAKE) srpm DISTDIR='$(or $(outdir),dist)'

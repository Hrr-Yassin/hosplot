# SPDX-License-Identifier: GPL-3.0-or-later
# Files only: installing never starts, stops or configures anything. See install.sh for that.
NAME    := hosplot
VERSION := $(shell sed -n 's/^VERSION = "\(.*\)"/\1/p' backend/hosplot)
UUID    := hosplot@hrr-yassin.github.io
DBUS    := io.github.hrr_yassin.Hosplot

DESTDIR       ?=
PREFIX        ?= /usr/local
BINDIR        ?= $(PREFIX)/bin
PKGLIBDIR     ?= $(PREFIX)/lib/$(NAME)
# Administrator directories by default; the RPM overrides them with the vendor ones.
UNITDIR       ?= /etc/systemd/system
UDEVRULESDIR  ?= /etc/udev/rules.d
DBUSPOLICYDIR ?= /etc/dbus-1/system.d
FIREWALLDDIR  ?= /etc/firewalld
DATADIR       ?= /usr/share
EXTENSIONDIR  ?= $(DATADIR)/gnome-shell/extensions/$(UUID)
DISTDIR       ?= dist

BACKEND   := control.py devices.py errors.py prepare.py service.py
EXTENSION := metadata.json client.js devices.js extension.js prefs.js qrDialog.js state.js
INSTALLED  = $(BINDIR)/$(NAME) $(addprefix $(PKGLIBDIR)/,$(BACKEND)) \
	$(UNITDIR)/hosplot.service $(UNITDIR)/hosplot-control.service \
	$(DATADIR)/dbus-1/system-services/$(DBUS).service $(DBUSPOLICYDIR)/$(DBUS).conf \
	$(DATADIR)/polkit-1/actions/io.github.hrr-yassin.hosplot.policy \
	$(UDEVRULESDIR)/80-hosplot.rules \
	$(FIREWALLDDIR)/zones/hosplot.xml $(FIREWALLDDIR)/policies/hosplot-out.xml

fill = mkdir -p $(dir $(DESTDIR)$(2)) && sed -e 's|@BINDIR@|$(BINDIR)|g' -e 's|@PKGLIBDIR@|$(PKGLIBDIR)|g' \
	$(1) > $(DESTDIR)$(2) && chmod 0644 $(DESTDIR)$(2)
put  = mkdir -p $(dir $(DESTDIR)$(2)) && install -m $(3) $(1) $(DESTDIR)$(2)

.PHONY: help install uninstall install-extension check extension dist srpm rpm clean

help:
	@echo 'check              run the tests that need no privileges'
	@echo 'extension          build the GNOME Extensions zip in $(DISTDIR)/'
	@echo 'srpm, rpm          build packages in $(DISTDIR)/ from the last commit'
	@echo 'install            copy the system files (see also install.sh)'
	@echo 'install-extension  copy the extension system-wide (see also install-extension.sh)'

install:
	$(call put,backend/hosplot,$(BINDIR)/$(NAME),0755)
	mkdir -p $(DESTDIR)$(PKGLIBDIR)
	install -m 0644 $(addprefix backend/,$(BACKEND)) $(DESTDIR)$(PKGLIBDIR)/
	$(call fill,data/hosplot.service.in,$(UNITDIR)/hosplot.service)
	$(call fill,data/hosplot-control.service.in,$(UNITDIR)/hosplot-control.service)
	$(call fill,data/$(DBUS).service.in,$(DATADIR)/dbus-1/system-services/$(DBUS).service)
	$(call put,data/$(DBUS).conf,$(DBUSPOLICYDIR)/$(DBUS).conf,0644)
	$(call put,data/io.github.hrr-yassin.hosplot.policy,$(DATADIR)/polkit-1/actions/io.github.hrr-yassin.hosplot.policy,0644)
	$(call put,data/80-hosplot.rules,$(UDEVRULESDIR)/80-hosplot.rules,0644)
	$(call put,data/firewalld-zone.xml,$(FIREWALLDDIR)/zones/hosplot.xml,0644)
	$(call put,data/firewalld-policy.xml,$(FIREWALLDDIR)/policies/hosplot-out.xml,0644)

uninstall:
	rm -f $(addprefix $(DESTDIR),$(INSTALLED))
	-rmdir $(DESTDIR)$(PKGLIBDIR)

install-extension:
	mkdir -p $(DESTDIR)$(EXTENSIONDIR)
	install -m 0644 $(addprefix extension/,$(EXTENSION)) $(DESTDIR)$(EXTENSIONDIR)/

check:
	python3 -B -m unittest discover -s tests
	node tests/ui-state.mjs

extension:
	mkdir -p $(DISTDIR)
	gnome-extensions pack extension --force --out-dir=$(DISTDIR) \
		$(foreach file,$(filter-out metadata.json extension.js prefs.js,$(EXTENSION)),--extra-source=$(file))

dist:
	mkdir -p $(DISTDIR)
	git archive --prefix=$(NAME)-$(VERSION)/ -o $(DISTDIR)/$(NAME)-$(VERSION).tar.gz HEAD

srpm: dist
	rpmbuild -bs packaging/hosplot.spec --define '_sourcedir $(abspath $(DISTDIR))' \
		--define '_srcrpmdir $(abspath $(DISTDIR))'

rpm: dist
	rpmbuild -bb packaging/hosplot.spec --define '_sourcedir $(abspath $(DISTDIR))' \
		--define '_rpmdir $(abspath $(DISTDIR))' --define '_builddir $(abspath $(DISTDIR))/build'

clean:
	rm -rf $(DISTDIR)

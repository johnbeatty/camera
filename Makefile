# make install [DESTDIR=...] [PREFIX=/usr]: the command, its launcher entry and icon.
# make check: the tests (no camera or display needed).
PREFIX ?= /usr
APPS = $(DESTDIR)$(PREFIX)/share/applications
ICONS = $(DESTDIR)$(PREFIX)/share/icons/hicolor/scalable/apps

.PHONY: install check

install:
	install -Dm755 bin/omarchy-camera $(DESTDIR)$(PREFIX)/bin/omarchy-camera
	install -Dm644 data/org.omarchy.camera.desktop $(APPS)/org.omarchy.camera.desktop
	install -Dm644 data/org.omarchy.camera.svg $(ICONS)/org.omarchy.camera.svg

check:
	python3 -m unittest discover -s tests

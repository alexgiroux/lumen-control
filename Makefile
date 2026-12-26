# make install [DESTDIR=...]   make deb   make test
VERSION := $(shell cat VERSION)
LIB     := $(DESTDIR)/usr/lib/lumen-control
SHARE   := $(DESTDIR)/usr/share

.PHONY: install deb test clean

install:
	install -d $(LIB)/i18n
	install -m644 src/*.py $(LIB)/
	install -m644 src/i18n/*.txt $(LIB)/i18n/
	install -m755 packaging/lumen-update-openrazer $(LIB)/
	install -Dm755 packaging/lumen-control $(DESTDIR)/usr/bin/lumen-control
	install -Dm755 packaging/lumen-remap $(DESTDIR)/usr/bin/lumen-remap
	install -Dm644 packaging/lumen-control.desktop $(SHARE)/applications/lumen-control.desktop
	install -Dm644 packaging/lumen-control-autostart.desktop $(DESTDIR)/etc/xdg/autostart/lumen-control.desktop
	install -Dm644 packaging/60-lumen-control.rules $(DESTDIR)/usr/lib/udev/rules.d/60-lumen-control.rules
	install -Dm644 packaging/io.lumencontrol.update-openrazer.policy $(SHARE)/polkit-1/actions/io.lumencontrol.update-openrazer.policy
	install -d $(DESTDIR)/usr/lib/modules-load.d
	echo uinput > $(DESTDIR)/usr/lib/modules-load.d/lumen-control.conf
	install -Dm644 docs/images/icon.png $(SHARE)/icons/hicolor/256x256/apps/lumen-control.png
	install -Dm644 LICENSE $(SHARE)/doc/lumen-control/copyright

deb:
	rm -rf build && mkdir -p build/root/DEBIAN dist
	$(MAKE) install DESTDIR=build/root
	sed 's/@VERSION@/$(VERSION)/' packaging/control.in > build/root/DEBIAN/control
	install -m755 packaging/postinst build/root/DEBIAN/postinst
	dpkg-deb --root-owner-group --build build/root dist/lumen-control_$(VERSION)_all.deb

test:
	python3 -m pytest -q tests

clean:
	rm -rf build dist

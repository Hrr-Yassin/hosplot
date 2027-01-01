%global uuid hosplot@hrr-yassin.github.io
%global pkglibdir %{_prefix}/lib/%{name}

Name:           hosplot
Version:        2.0.1
Release:        1%{?dist}
Summary:        Share a Wi-Fi connection as a hotspot with a single adapter

License:        GPL-3.0-or-later
URL:            https://github.com/Hrr-Yassin/fedora-hosplot
Source0:        %{name}-%{version}.tar.gz

BuildArch:      noarch
BuildRequires:  firewalld-filesystem
BuildRequires:  make
BuildRequires:  python3-devel
BuildRequires:  systemd-rpm-macros
# Tests
BuildRequires:  nodejs
BuildRequires:  python3-dbus
BuildRequires:  python3-gobject-base
BuildRequires:  python3-qrcode

Requires:       dnsmasq
Requires:       hostapd
Requires:       iproute
Requires:       iproute-tc
Requires:       iw
Requires:       NetworkManager
Requires:       nftables
Requires:       polkit
Requires:       python3-dbus
Requires:       python3-gobject-base
Requires:       python3-qrcode
Requires:       firewalld-filesystem
Recommends:     (gnome-shell-extension-%{name} if gnome-shell)
%{?systemd_requires}

%description
Hosplot shares the Wi-Fi network a computer is connected to as a second,
protected Wi-Fi network, using one adapter for both. Guests reach the Internet
but not the local network, and can be limited or blocked individually.

%package -n gnome-shell-extension-%{name}
Summary:        GNOME Quick Settings controls for Hosplot
Requires:       %{name} = %{version}-%{release}
Requires:       gnome-shell >= 50

%description -n gnome-shell-extension-%{name}
Turns the Hosplot hotspot on and off from GNOME Quick Settings, shows a QR code
for phones, and manages connected devices.

%prep
%autosetup

%build
# Nothing to compile.

%install
%make_install PREFIX=%{_prefix} BINDIR=%{_bindir} PKGLIBDIR=%{pkglibdir} \
    UNITDIR=%{_unitdir} UDEVRULESDIR=%{_udevrulesdir} DATADIR=%{_datadir} \
    DBUSPOLICYDIR=%{_datadir}/dbus-1/system.d FIREWALLDDIR=%{_prefix}/lib/firewalld
%make_build install-extension DESTDIR=%{buildroot} DATADIR=%{_datadir}
%py3_shebang_fix %{buildroot}%{_bindir}/%{name}
install -d -m 0700 %{buildroot}%{_sharedstatedir}/%{name}

%check
%make_build check

%post
%systemd_post hosplot.service hosplot-control.service
%firewalld_reload
%udev_rules_update

%preun
%systemd_preun hosplot.service hosplot-control.service

%postun
%systemd_postun_with_restart hosplot-control.service
%systemd_postun hosplot.service
%firewalld_reload

%files
%license LICENSE
%doc README.md CHANGELOG.md docs/*.md
%{_bindir}/%{name}
%{pkglibdir}/
%{_unitdir}/hosplot.service
%{_unitdir}/hosplot-control.service
%{_udevrulesdir}/80-hosplot.rules
%{_datadir}/dbus-1/system-services/io.github.hrr_yassin.Hosplot.service
%{_datadir}/dbus-1/system.d/io.github.hrr_yassin.Hosplot.conf
%{_datadir}/polkit-1/actions/io.github.hrr-yassin.hosplot.policy
%{_prefix}/lib/firewalld/zones/hosplot.xml
%{_prefix}/lib/firewalld/policies/hosplot-out.xml
%dir %attr(0700,root,root) %{_sharedstatedir}/%{name}
%ghost %attr(0600,root,root) %{_sysconfdir}/hosplot.conf

%files -n gnome-shell-extension-%{name}
%license LICENSE
%{_datadir}/gnome-shell/extensions/%{uuid}/

%changelog
* Fri Jan 01 2027 Hrr-Yassin <Hrr-Yassin@users.noreply.github.com> - 2.0.1-1
- Show the QR code directly in Quick Settings
- Keep working after Polkit restarts

* Fri Jan 01 2027 Hrr-Yassin <Hrr-Yassin@users.noreply.github.com> - 2.0.0-1
- First package, under the new name Hosplot

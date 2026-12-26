# Sona Telegram for Fedora (44 and newer).
#
# One package for every Fedora: it is all Python, and TDLib, GTK and
# GStreamer come from Fedora itself. tools/test-fedora.py builds it,
# installs it and tries it on a real Fedora.

# The package also says where its updates come from: Sona's package source on
# sonalinux.com, where packaging/fedora/publish.sh puts new versions. For a
# package of your own, without that: rpmbuild --without updates.
%bcond_without updates

Name:           sona-telegram
Version:        2.5.0
Release:        1
Summary:        Telegram, made for screen readers
License:        GPL-3.0-or-later
URL:            https://github.com/sona-linux/sona-telegram
Source0:        %{url}/archive/refs/tags/v%{version}/%{name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  desktop-file-utils
BuildRequires:  libappstream-glib
BuildRequires:  python3-devel
# What the unit tests use, the same as the program itself.
BuildRequires:  gstreamer1-plugins-bad-free
BuildRequires:  gstreamer1-plugins-base
BuildRequires:  gstreamer1-plugins-good
BuildRequires:  gtk3
BuildRequires:  libnice-gstreamer1
BuildRequires:  python3-gobject
BuildRequires:  tdlib >= 1.8.70

Requires:       adwaita-icon-theme
Requires:       gstreamer1-plugins-base
Requires:       gstreamer1-plugins-good
Requires:       gtk3
Requires:       hicolor-icon-theme
Requires:       python3-gobject
Requires:       shared-mime-info
Requires:       tdlib >= 1.8.70
Requires:       xdg-utils
# For calls: WebRTC, and the way to the other computer.
Requires:       gstreamer1-plugins-bad-free
Requires:       libnice-gstreamer1
# Speaking of new messages while the window is closed (spd-say).
Requires:       speech-dispatcher-utils
# Music in the M4A format, and other sounds that GStreamer's own parts
# don't know.
Recommends:     gstreamer1-plugin-libav
# The sound of a new message (canberra-gtk-play), and where Downloads is.
Recommends:     libcanberra-gtk3
Recommends:     sound-theme-freedesktop
Recommends:     xdg-user-dirs

%description
A Telegram program that is made to be used with a screen reader and the
keyboard: a plain window with lists that Orca reads, a key and a button for
everything, voice messages, calls, voice chats, and new messages said aloud.
Telegram's own library, TDLib, does all of Telegram's work.

It comes from the Sona team (sonalinux.com) and is not made by Telegram.

%prep
%autosetup

%build
# All Python: nothing to build.

%install
install -d %{buildroot}%{_datadir}/%{name}
cp -pr sona_telegram %{buildroot}%{_datadir}/%{name}/
find %{buildroot}%{_datadir}/%{name} -name __pycache__ -prune -exec rm -rf {} +
install -Dpm755 packaging/sona-telegram %{buildroot}%{_bindir}/%{name}
install -Dpm644 data/sona-telegram.desktop %{buildroot}%{_datadir}/applications/%{name}.desktop
install -Dpm644 data/sona-telegram-autostart.desktop %{buildroot}%{_sysconfdir}/xdg/autostart/%{name}.desktop
install -Dpm644 data/sona-telegram.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg
install -Dpm644 data/org.sona.Telegram.metainfo.xml %{buildroot}%{_metainfodir}/org.sona.Telegram.metainfo.xml
%if %{with updates}
# Where its updates come from: dnf and GNOME Software read these.
install -Dpm644 packaging/fedora/sona.repo %{buildroot}%{_sysconfdir}/yum.repos.d/sona.repo
install -Dpm644 packaging/fedora/RPM-GPG-KEY-sona %{buildroot}%{_sysconfdir}/pki/rpm-gpg/RPM-GPG-KEY-sona
%endif
%py_byte_compile %{python3} %{buildroot}%{_datadir}/%{name}

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/%{name}.desktop
desktop-file-validate %{buildroot}%{_sysconfdir}/xdg/autostart/%{name}.desktop
appstream-util validate-relax --nonet %{buildroot}%{_metainfodir}/org.sona.Telegram.metainfo.xml
HOME=$PWD/test-home NO_AT_BRIDGE=1 %{python3} -m unittest discover -s tests

%if %{with updates}
%posttrans
# Fedora has to know the key before the first update comes: its Software
# program can't ask about keys, and then installs no updates at all. The list
# of keys is locked until this installation is done, so this starts beside it
# and tries until it may, for ten minutes at most.
systemd-run --quiet --no-block --collect --unit=sona-packages-key --property=RuntimeMaxSec=600 /bin/sh -c \
    'cd %{_sysconfdir}/pki/rpm-gpg || exit
    while [ -e RPM-GPG-KEY-sona ] && ! rpmkeys --import RPM-GPG-KEY-sona 2>/dev/null; do sleep 1; done' \
    >/dev/null 2>&1 || :
%endif

%files
%license LICENSE
%doc README.md
%{_bindir}/%{name}
%{_datadir}/%{name}/
%{_datadir}/applications/%{name}.desktop
%{_datadir}/icons/hicolor/scalable/apps/%{name}.svg
%{_metainfodir}/org.sona.Telegram.metainfo.xml
%config(noreplace) %{_sysconfdir}/xdg/autostart/%{name}.desktop
%if %{with updates}
%config(noreplace) %{_sysconfdir}/yum.repos.d/sona.repo
%{_sysconfdir}/pki/rpm-gpg/RPM-GPG-KEY-sona
%endif

%changelog
* Sat Dec 26 2026 The Sona team <packages@sonalinux.com> - 2.5.0-1
- Live streams and voice chats with very many listeners, and those that
  somebody sends with another program, like OBS.

* Sat Dec 26 2026 The Sona team <packages@sonalinux.com> - 2.4.0-1
- Voice chats of groups, and live streams of channels.

* Sat Dec 26 2026 The Sona team <packages@sonalinux.com> - 2.3.0-1
- Calls between two people. They need two more parts of GStreamer, webrtcbin
  and the one of libnice.
- "Do not disturb" of GNOME, KDE, MATE and Cinnamon is kept.

* Sat Dec 26 2026 The Sona team <packages@sonalinux.com> - 2.2.1-1
- New versions come with Fedora's own updates: the package says where they
  are, in /etc/yum.repos.d/sona.repo.

* Sat Dec 26 2026 The Sona team <packages@sonalinux.com> - 2.2.0-1
- Several accounts: three, and one more for each with Premium. The window
  shows one of them, and new messages of all are told.

* Sat Dec 26 2026 The Sona team <packages@sonalinux.com> - 2.1.0-1
- Stories: whose there are, looking at them, answering, reacting, and
  posting a photo of your own.

* Fri Dec 25 2026 The Sona team <packages@sonalinux.com> - 2.0.0-1
- The window is laid out like Unigram, with its keys, and has most of what
  Unigram can do.
- New messages and what counts as read go by Telegram's own rules: mentions,
  muted topics, reminders, what came while the computer was off.

* Fri Dec 25 2026 The Sona team <packages@sonalinux.com> - 1.3.0-1
- First package for Fedora.

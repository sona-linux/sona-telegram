Sona Telegram
=============

Telegram, made for screen readers. A plain window with a list of chats
and a list of messages, that Linda, Orca and other screen readers read
well, and that tells you about new messages even when its window is
closed. Made for Sona (https://github.com/chasecichorz/Sona), and works
on any Linux with GTK 3.

All of Telegram's own work (the network, the encryption, the database)
is done by TDLib, Telegram's own library. Sona Telegram only shows what
TDLib says, and asks it for what you do.

Free software, under the GNU General Public License, version 3 or later.


The Telegram API ID
-------------------

Sona Telegram uses the Telegram API. It is not an official Telegram
program, and it is not made by Telegram.

Telegram lets a program in only with an API ID of its own. There is none
in this repository. Sona has one for everyone: when Sona Telegram finds
no API ID, it fetches Sona's from https://sonalinux.com/telegram-api.json
(over HTTPS, with the certificate checked, and a short wait at most). It
checks the answer, saves it as ~/.config/sona-telegram/api.json, which
only you can read (mode 600), and uses it. It is fetched only once.

Your own api.json always wins: it is never overwritten, and nothing is
fetched while it is there. If the fetch does not work (no internet, or a
wrong answer), the window says so, and Try again fetches again. You can
also make an API ID of your own:

1. Open https://my.telegram.org in a web browser, and log in with your
   phone number. Telegram sends a code to your Telegram app.
2. Choose "API development tools".
3. Fill in the form. App title: Sona Telegram. Short name: sonatelegram.
   Platform: Desktop. The other boxes may stay empty.
4. Telegram shows an api_id (a number) and an api_hash (32 letters and
   digits).
5. Make the file ~/.config/sona-telegram/api.json, with your two values:

       {"api_id": 1234567, "api_hash": "0123456789abcdef0123456789abcdef"}

6. In Sona Telegram, choose Try again.

Sona Telegram looks for the API ID in these places, and the first one
found counts:

- the file named by SONA_TELEGRAM_API (for testing),
- ~/.config/sona-telegram/api.json (your own),
- /etc/sona/telegram-api.json (one a system hands out to everyone),
- one built into the package: package.nix takes apiFile, a private file
  like the one above, for example
  `sona-telegram.override { apiFile = /path/to/telegram-api.json; }`.
  It then sits in the Nix store, which every account can read.
- Sona's, fetched as above. SONA_TELEGRAM_API_URL names another address
  (for tests); plain http is allowed only with
  SONA_TELEGRAM_API_ALLOW_HTTP=1.

Keep the api_hash out of public repositories.


Logging in
----------

Type your phone number with its country code, then the code Telegram
sends you, then your two-step verification password if you have one.
Each is a box of its own, with its name read out. A mistake is said in
plain words. Telegram, then Log out, in the menu (F10) logs this
computer out again.


Keys
----

In the list of chats:

- Up and Down arrows: your chats. Each says its name, the number of
  unread messages, whether it is pinned or muted, and the last message.
- Enter: open the chat.
- Control+F: search the chats by name. Escape clears the search.

In a chat, the messages are in a list, the newest at the bottom. Each
reads "who, when: what", then what it replies to, where it was forwarded
from, whether it was edited, its reactions, and its attachments, in words.

- Up and Down arrows: read. Up on the first message loads older ones.
- Control+End: the newest message.
- F2: say the selected message again.
- R: reply to it. E: edit your own message. Delete: delete it, after a
  question (for everyone, or only for you).
- Space or Enter on a voice message: play it. Escape stops it.
- Control+O: open the attachment. Control+S: save it in Downloads.
- Control+R: record a voice message. Control+R again sends it, Escape
  throws it away. What is going on is shown, and said.
- Control+N or Alt+M: the message box. Enter sends, Shift+Enter starts
  a new line. Escape stops a reply or an edit, and then leaves the box.
- Control+F: search the chat. Enter finds; F3 goes to the next older
  match, Shift+F3 to the next newer one.
- Escape: back to the chats.

Everywhere: F1 for help, F10 for the menu (Settings, Log out, Quit),
Control+Q to quit.

None of these keys is used by Linda, Orca or the Sona desktop inside a
window. The message list has the plain role "list", so Linda leaves its
letter keys (R, E) to it, instead of searching the list by first letter.


New messages
------------

- Where you are reading, a new message is read out and marked read.
- In another chat, you hear your sound pack's message sound and a spoken
  notice ("Message from Alice: ..." or "Book Club, from Bob: ..."), the
  way Sona's notifications sound. Muted chats stay quiet.
- Settings, Speak new messages: All chats, Only private chats, or Off.
  Also: Play a sound for new messages.
- Sona's "do not disturb" (sona-notify quiet on) silences them too.
- Sona Telegram starts when you log in (sona-telegram --background), so
  notices come while its window is closed. Closing the window keeps it
  running; Control+Q quits. Switch the login entry off in Sona Manager,
  Startup Programs (it is /etc/xdg/autostart/sona-telegram.desktop). If
  you never logged in, the login entry stops at once.

Where you were in each chat is kept, and a chat opens at its first
unread message.


Privacy
-------

- TDLib's database (your login and your chats) is in
  ~/.local/share/sona-telegram, which only you can read (mode 700).
- Nothing is logged with message text. TDLib's own log is off, unless
  SONA_TELEGRAM_DEBUG is set.
- Settings are in ~/.config/sona-telegram/settings.json; where you were
  in each chat (message numbers only) in
  ~/.local/state/sona-telegram/positions.json.
- Spoken notices go to the screen reader; nothing is kept of them.


Building and testing
--------------------

    nix build                       the program, with its unit tests
    nix flake check                 also the window test, on a hidden display

The tests never connect to Telegram, nor to sonalinux.com: Sona's API ID
comes from a stand-in server on 127.0.0.1. They use a stand-in for TDLib
(tests/standin_td.py) that answers the same JSON with a made-up account
and chats. The window test (tests/ui_test.py) runs on a private hidden
display, with its own folders, D-Bus and stand-ins for speech and sound,
and checks the login, the chats, a chat's messages, sending, replying,
editing, deleting, voice messages, attachments, new message notices, the
Tab order and the names a screen reader reads.

Without Nix: Python 3, PyGObject, GTK 3, GStreamer (base and good
plugins) and TDLib's libtdjson. Run `python3 -m sona_telegram`.

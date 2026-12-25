Sona Telegram
=============

Telegram, made for screen readers. A plain window with a list of chats
and a list of messages, that Linda, Orca and other screen readers read
well, and that tells you about new messages even when its window is
closed. Made for Sona (https://github.com/sona-linux/sona), and works
on any Linux with GTK 3.

All of Telegram's own work (the network, the encryption, the database)
is done by TDLib, Telegram's own library. Sona Telegram only shows what
TDLib says, and asks it for what you do.

Free software, under the GNU General Public License, version 3 or later.


Getting it
----------

On Sona, it is in Sona Manager, with the other programs.

On Fedora (44 or newer), with GNOME, KDE or any other desktop:

1. Open this address in your web browser. It downloads the program:
   https://sonalinux.com/fedora/sona-telegram.rpm
2. Open the downloaded file, from the browser or the Files program. Your
   software program opens. Choose Install, and type your password.
3. Sona Telegram is now with your other programs.

Or in a terminal, in one line:

    sudo dnf install https://sonalinux.com/fedora/sona-telegram.rpm

Everything else it needs (TDLib, GTK, GStreamer) comes from Fedora. New
versions come with Fedora's own updates: the package adds the address
sonalinux.com/fedora, whose packages are signed with the Sona team's key.
To be without those updates, switch off "Sona's programs for Fedora" in
your software program, or in /etc/yum.repos.d/sona.repo.

On any other Linux with Python 3, GTK 3 and TDLib: see Building and
testing, at the end.

It works with Orca, Fedora's screen reader. In GNOME, Super+Alt+S
switches Orca on and off.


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
- Control+M: the selected chat's shared media. Control+I: its info.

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
- Control+M: the chat's shared media. Control+I: its info.
- Escape: back to the chats.

Everywhere: F1 for help, F10 for the menu (Shared media, Chat info,
Settings, Log out, Quit), Control+Q to quit.

Every one of these has a button too (see Buttons, below), for the mouse,
a touch screen, or someone helping you.

None of these keys is used by Linda, Orca or the Sona desktop inside a
window. The message list has the plain role "list", so Linda leaves its
letter keys (R, E) to it, instead of searching the list by first letter.
The list of shared media has that role too, so a typed letter starts a
search there.


Shared media
------------

Control+M, in the list of chats or in a chat, shows everything shared in
that chat by kind, the way Telegram's own apps do in a chat's info.

First comes the list of kinds (Alt+K): Photos, Videos, Photos and
videos, Files, Links, Music, Voice messages, Video messages, GIFs,
Polls, Mentions, Pinned messages and Chat photos. Each says how many
there are; kinds with none are left out.

Enter or Tab goes to what was shared. Each item says what it is first,
then who sent it and when: a file its name and size, a link its title
and address, music its title, performer and length, a voice message who
sent it, when, and how long it is. More are loaded as you go down, and
the end of the list is said.

- Enter: open it, or play it. Voice messages and music play in the
  window; Escape stops them.
- Control+O: open it with the usual program. Control+S: save it in
  Downloads. Control+L: copy a link.
- Control+G: go to the message in its chat.
- F2: say the item again.
- Typing a letter, Control+F or Alt+F: the Search box (Find). What you
  type there finds the items with those words. Enter or Down goes back
  to the list; Escape clears the search.
- Alt+A, Search all chats: the same kinds from all your chats. Each item
  then also says which chat it is in. (Mentions and Pinned messages are
  only for one chat: Telegram does not search those across chats.)
- Alt+I, Chat info. Escape or Alt+B: back to where you were.

Under the list of kinds is a button for each kind, and the one shown
says it is pressed. Tab comes to them once: the Left and Right arrows go
from one to the next, and Enter or Space shows that kind. Beside the
Search box is Clear search. Under what was shared are buttons for the
selected item: Open, Play (Stop playing while it plays), Save, Copy
link, Go to the message, Say again, and More, which loads more.

Sona Telegram asks TDLib for these with getChatMessageCount,
searchChatMessages and searchMessages, a page of 50 at a time.


Chat info
---------

Control+I, in the list of chats, in a chat or in Shared media, says what
the chat is: its name, whether it is a private chat, a group or a
channel, what it is about, its public or invite link, a person's phone
number when you can see it, and how many members or subscribers it has.

- Alt+L or Control+L: copy the link.
- Alt+M or Control+M: its shared media.
- The list of members (or of a channel's subscribers), when Telegram
  lets you see them: each says the name, and whether they are the owner,
  an admin, a bot, or online. More are loaded as you go down. When the
  admins hid the members, or only admins may see them, you hear that
  instead.
- Enter on a member, or the button Open a chat with this member
  (Alt+O): your private chat with them. More members (Alt+R) loads more.
- Escape or Alt+B: back to where you were.


Buttons
-------

Every action has a button as well as its key. Each button's name is
read first, then what it does and its key (its tooltip, which is also
what a screen reader reads as its description). Alt and the underlined
letter presses a button, as do Space and Enter on it.

- The list of chats: Open chat (Alt+O), Shared media (Alt+M), Chat info
  (Alt+I).
- A chat, after the message box: Send (Alt+S), Voice message (Alt+V).
  For the selected message: Reply (Alt+R), Edit (Alt+E), Delete (Alt+D),
  Play (Alt+P; it says Stop playing while it plays), Open attachment
  (Alt+O), Save attachment (Alt+A), Say again (Alt+G). Then Older
  messages (Alt+L), Newest message (Alt+W), Find in this chat (Alt+F),
  Shared media, Chat info (Alt+I) and Back to chats (Alt+B).
- While you reply, edit or record, one button beside the message box
  stops it: Stop replying, Stop editing, or Throw away the voice
  message.
- The search in a chat: Find, Next older match, Next newer match and
  Close search, beside the search box.
- Shared media: a button for each kind; Clear search (Alt+C); Open
  (Alt+O), Play (Alt+P), Save (Alt+S), Copy link (Alt+L), Go to the
  message (Alt+G), Say again (Alt+N), More (Alt+M); Search all chats
  (Alt+A), Chat info (Alt+I), Back (Alt+B).
- Chat info: Copy the link (Alt+L), Shared media (Alt+M), Open a chat
  with this member (Alt+O), More members (Alt+R), Back (Alt+B).
- Help, Settings, Log out and Quit are in the menu bar (F10).

Tab goes through a page in the order its parts are on the screen. From
a list, Tab leaves the list instead of going through its rows.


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
  running; Control+Q quits. Settings, Start when you log in, switches
  that off, for you only (on Sona, also Sona Manager, Startup Programs).
  If you never logged in to Telegram, it stops at once at login.
- On Sona, the notices are said by your screen reader. On another Linux
  they are said by Speech Dispatcher (spd-say), in its own voice.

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
    python3 tools/test-fedora.py    builds the Fedora package and tries it on
                                    a real Fedora, in a hidden machine
    python3 tools/test-fedora-speech.py --rpm FILE
                                    the same on Fedora's own desktop, with
                                    Orca, and what is heard written down

The tests never connect to Telegram, nor to sonalinux.com: Sona's API ID
comes from a stand-in server on 127.0.0.1. They use a stand-in for TDLib
(tests/standin_td.py) that answers the same JSON with a made-up account
and chats. The window test (tests/ui_test.py) runs on a private hidden
display, with its own folders, D-Bus and stand-ins for speech and sound,
and checks the login, the chats, a chat's messages, sending, replying,
editing, deleting, voice messages, attachments, shared media of every
kind (counts, pages, search, all chats, open, save, play, copy, go to
the message), chat info and members, new message notices, the Tab order
and the names a screen reader reads. It presses every button too, and
checks that each does what its key does.

Without Nix: Python 3, PyGObject, GTK 3, GStreamer (base and good
plugins) and TDLib's libtdjson (1.8.70 or newer). Run
`python3 -m sona_telegram`. SONA_TELEGRAM_TDJSON names a libtdjson in
another place.

The Fedora package is packaging/fedora/sona-telegram.spec: one package
for every Fedora, made only of Python, with everything else from Fedora.

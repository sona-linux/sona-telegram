Sona Telegram
=============

Telegram, made for screen readers. Its window is laid out like Unigram,
the Telegram program for Windows that many blind people use, and has its
keys. Linda, Orca and other screen readers read it well, and it tells
you about new messages even when its window is closed. Made for Sona
(https://github.com/sona-linux/sona), and works on any Linux with GTK 3.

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
   software program opens. Choose Install (Alt+I in GNOME), and type your
   password.
3. Sona Telegram is now with your other programs.

Or in a terminal, in one line:

    sudo dnf install https://sonalinux.com/fedora/sona-telegram.rpm

Everything else it needs (TDLib, GTK, GStreamer) comes from Fedora.

New versions come with Fedora's own updates: in the software program,
where they are a part of the system updates, or with "sudo dnf upgrade" in
a terminal. If you installed version 2.2.0 or an older one, do the three
steps once more: the older ones did not know where new versions are. Your
login and your settings stay.

The file /etc/yum.repos.d/sona.repo says where the updates come from, and
how to stop them. Every package there is signed, and Fedora refuses one that
is not. This is the key of Sona's packages, which Fedora learns when you
install the program:

    02C0 CA37 DAB0 A236 A024  829D 5012 C26F A4DA 0243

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
plain words. A code can also be sent again, and a new password can be
made with a code from your recovery email.


Several accounts
----------------

You can be logged in to more than one account, with a phone number for
each: three, and one more for each that has Premium, as in Telegram's
own programs. In the main menu (F10), Add an account opens the login
page. Escape goes back to the account that you have.

The window shows one account at a time, and its title says whose it is.
The main menu lists them all, with how many chats have new messages in
each; Enter on one goes to it. Control+Shift+1 is the first account,
Control+Shift+2 the second, and so on.

New messages of the others are said too, with the name of the account
first: "For Sam Work. Message from Alice: ...". Settings, Accounts, has a
box to be told only those of the account that you see. There you can
also log out of one, and the others stay.


The window
----------

It is laid out like Unigram, the Telegram program for Windows, and has
its keys, and those of UnigramPlus, the add-on many blind people use
with it. Who knows them is at home here.

On the left, from the top: the main menu button, the Search box, New
message, the chat folders, your chats, and Chats and Settings at the
bottom. On the right: the open chat, with its name (Enter there opens
its info), its buttons, the pinned message, the messages, and below them
Attach, the message box, Emoji, and Send or Record. When the window is
narrow, one side is shown at a time.

Tab goes through these in that order. A list, a row of buttons and a row
of tabs is one stop each; the arrow keys go through it.

The menu key, or Shift+F10, opens a menu on a chat, a message, a folder
or a member, with everything you can do with it. Everything that has a
key also has a button or a place in a menu, and says its key there.
F1 lists all keys.


Keys everywhere
---------------

- F1, or Alt+H: help. F10, or Alt+M: the main menu.
- Control+E: search your chats, people and messages.
- Control+N: write to somebody, or make a group or a channel.
- Alt+1: the chats. Alt+2: the last message. Alt+3: the first unread
  message. Alt+4: the chat folders. Alt+5: the chat's name. Alt+6: the
  topics of a group; in Saved Messages, what you saved from each chat.
- Alt+D: the message box, and back to the messages.
- Alt+T: say which chat is open, and whether they are there.
- Alt+Down and Alt+Up: the next chat, and the one before it.
  Control+Tab: the chat you were in before.
- Control+1 to Control+8: a chat folder. Control+9: the archive.
  Control+0: Saved Messages.
- Control+Shift+1 to Control+Shift+6: another of your accounts.
- Alt+Left and Alt+Right: back to where you were, and forward again.
- Alt+P: pause what plays, and go on. Alt+S: faster. Alt+E: stop it.
- Alt+Shift+C: call the person of this chat; in a group, go to its voice
  chat. Alt+Y, Alt+N and Alt+A are for a call, or a voice chat, that goes
  on; see Calls and Voice chats.
- Control+comma: the settings. Control+J: your downloads. Control+L:
  lock the window, when it has a passcode.
- Escape: stops what is going on, or goes one step back.
- Control+W: close the window; new messages are still said. Control+Q:
  quit.


The chats
---------

Each chat says its name, whether it is pinned or muted, how many new
messages it has, and the last one. Archived chats come first.

- Enter: open it. It opens at the first unread message, or where you
  were.
- Delete: delete the chat, or leave the group, after a question.
- Control+Space: choose several chats; buttons under them mute, archive,
  read or delete them all.
- The menu key: pin, mute, archive, folders, mark as read or unread,
  block, clear the history, and more.


Stories
-------

Above your chats, one row says how many chats have stories, and how many
have new ones. Enter opens the list of them, and Enter on a chat its
stories, one row for each: what it is, its words, its links, and when it
was posted. The story you are on counts as seen, and whoever posted it
can see that.

- Enter: show the photo, or play the sound of the video, and pause it.
- Typing: your answer. It goes into the box under the stories, and Enter
  sends it into the chat with them.
- The menu key: react, open the video in another program, its links,
  copy or translate the words, send it to somebody, and more.
- Next, under the stories: the next chat with new ones.
- New story posts a photo, with a few words, for everybody, your
  contacts, your close friends, or people you choose. Of your own you
  can see who has seen them, change the words and who sees them, keep
  them on your profile, and delete them.
- Stories you don't want to see can be hidden, in the menu of the chat.
  Settings, Notifications and sounds, New stories of people: be told of
  each new one, or not. It is off, as in Telegram's own programs.


Calls
-----

Call, beside the name of a person in your chat with them, calls them. So
do the menu of a chat, Chat info, your contacts, and Alt+Shift+C. You
hear a tone while it rings there. A window shows the call, with a button
for everything; F1 there says its keys.

When somebody calls you, it rings, and that window comes to the front and
says who it is, whatever program you are in. Answer has the keyboard. For
the first second, and as long as you go on typing something else, its
keys do nothing, so that you don't take a call by accident.

- Alt+Y: take the call. Alt+N: don't take it, or hang up.
- Alt+A: your microphone off, or on again.
- F2, or Alt+T: who it is, how long you talk already, and whether the
  microphones are on.
- Escape: to your chats, and the call goes on. They have a row for it at
  the top, and the same keys work there. While it rings, Escape stops the
  ringing and puts the window away.
- Microphone and speaker: which ones are used, also in the middle of the
  call. With headphones, the other person does not hear your screen
  reader.
- Write to them: opens your chat, to send something while you talk.
- Emoji to compare: four small pictures, by name. When the other person
  has the same four, nobody else can listen, not even Telegram.

Calls, in the main menu, has all your calls so far. Settings, Calls, says
who may call you, whether this computer rings at all (all your devices
with Telegram do), and has the ring, the microphone, the speaker, and
taking out echo and noise.

You talk without a picture: you can take somebody's video call, and hear
each other. The sound is encrypted from your computer to theirs. It goes
the straight way between the two when Telegram and the settings of both
of you allow that, else through Telegram's servers, which can't listen.
The other side can find out your internet address by the straight way;
Direct connection, in the same settings, switches it off. Calls don't go
through a proxy.

Calls are new (version 2.3.0). They were tried between two of these
programs, and with the part for calls of a web browser, which is the same
as in Telegram's own programs. If one does not work for you, please tell
the Sona team who had which program.


Voice chats
-----------

In a group, many people can talk with each other: that is its voice chat.
In a channel it is called a live stream. The list of chats says "voice
chat now" when one goes on. Open the group, and the button Join the voice
chat, above the messages, takes you in. So do Alt+Shift+C, the menu of the
group, the message that somebody started it, and a link to it.

You come in with your microphone off. A window shows the voice chat, with
a button for everything; F1 there says its keys.

- Alt+A: your microphone on, or off again. Where you may only listen, it
  raises your hand, and an admin can let you speak.
- Alt+N: leave. So do Control+W, and closing the window.
- F2, or Alt+T: how many people are there, who speaks now, and whether
  your microphone is on.
- Tab goes to the people. Each row says whether the microphone is on, and
  who wants to speak. While you are on somebody, your screen reader is not
  told again and again that they speak, or it would talk over them.
- Left and Right arrows, on somebody: quieter or louder, for you. Enter:
  mute them for you, write to them, and more.
- Alt+D: the box for a message to everybody there. What others write is
  said, and kept in a list.
- Escape: to your chats, and the voice chat goes on. They have a row for
  it at the top.

Who comes and who goes is said, as long as there are at most 30 people.
Voice chat options, or F10, switches that off, and also that messages are
said.

In a group or channel that you run, Start a voice chat, beside its name,
starts one, now or up to 8 days later. As an admin you can let people
speak and mute them, invite people, copy a link, give it a title, let new
people only listen, stop the messages, record it (Telegram puts that into
your Saved Messages), and end it for everybody. Where you may also speak
as the group, or as a channel of yours, you are asked as whom.

When somebody calls you meanwhile, you can take the call, and leave the
voice chat with that. When the connection goes, the program looks for it
again for two minutes, and your microphone stays as it was.

Where very many listen, Telegram sends all voices as one stream: in a
channel from about 30 listeners on, in a group from about 1000. You hear
everybody about three seconds later then. The rest stays the same: who
speaks is known, and you make somebody quieter or louder. As soon as an
admin lets you speak, you are there in the usual way, without the delay.

A live stream can also come from another program, like OBS, mostly with a
picture. You hear its sound, and nobody can speak there. When you run a
channel or a group, you can send like that too: in Start a live stream,
check Send with another program. You then see the server and the key that
OBS asks for, with buttons to copy them. Keep the key to yourself: who has
it can send there. The options of the live stream show both again.

The sound goes to Telegram's servers, and from there to everybody. It is
encrypted on the way; but, unlike in a call between two people, Telegram
could listen.

Voice chats are new (version 2.4.0; as one stream: 2.5.0). They were tried
between several of these programs and with the part for calls of a web
browser, with a server of our own in the middle, but not yet with
Telegram's. If one does not work for you, please tell the Sona team.


The messages
------------

A message says who sent it, what it answers, where it was forwarded
from, what it says, when it was sent, whether it was edited or seen, and
its reactions. Photos, files, voice messages, polls and all other kinds
are said in words.

- Up and Down arrows: read. Older ones are loaded as you go up.
- Typing: what you type goes into the message box.
- Enter: reply. Backspace: edit your own message. Delete: delete it,
  after a question.
- Space: play a voice message or music, and pause it; open a photo or a
  file; vote in a poll.
- Alt+F: forward it. Control+C: copy its words. Control+S: save its
  file in your Downloads folder.
- Left arrow: say the message it replies to; twice goes to it.
- Alt+W: when it was sent, who has seen it, and its reactions.
- Alt+C: its words in a window, to read them line by line.
- F2: say it again. Control+Space: choose several.
- Control+Right and Control+Left: ten seconds on or back in what plays.
- Control+F: search the chat. F3 goes to the next older match, Shift+F3
  to the next newer one.
- The menu key: react, quote a part, reply in another chat, pin, copy its
  link, see who read or voted, translate it, write down a voice message,
  the links and buttons in it, and more.

A bot's buttons stand under its message, and are one Tab stop.


Writing
-------

- Enter sends, Shift+Enter starts a new line. Up in the empty box edits
  your last message. Control+Up and Control+Down choose the message you
  reply to.
- Control+B, Control+I, Control+U: bold, italic, underlined.
  Control+Shift+X, M, P: crossed out, like typed code, hidden.
  Control+Shift+period: a quote. Control+K: a link. Control+Shift+N:
  plain again. **bold** and the like work too, as in Telegram's own
  programs.
- After @ come the names of members, after a colon emoji, after a slash
  a bot's commands. Down goes through the suggestions, Tab takes one.
- Bots that find things for you: @gif cat, @pic sunset, @wiki Texas,
  @youtube piano. What they find comes as suggestions; Tab sends one.
- Control+O: send files. Alt+Shift+A: everything you can send: photos,
  files, music, a poll, a checklist, a place, a contact. Files and
  pictures can also be pasted.
- Control+R records a voice message, and sends it when you press it
  again. Control+P pauses it, Control+D throws it away.
- Send options, beside Send: without a sound, at a time you choose, or
  when they are online.
- Control+Shift+E, S, G: emoji, stickers, GIFs.

What you wrote and did not send is kept as a draft, on all your devices.


Shared media and Chat info
--------------------------

Control+M, in the list of chats or in a chat, shows everything shared in
that chat by kind, the way Telegram's own apps do in a chat's info:
photos, videos, files, links, music, voice messages, video messages,
GIFs, polls, mentions, pinned messages and chat photos. Each kind says
how many there are; kinds with none are left out. Enter or Tab goes to
what was shared; more are loaded as you go down.

- Enter: open it, or play it. Control+O: open it with the usual program.
  Control+S: save it. Control+L: copy a link. Control+G: go to the
  message. Delete: delete it, after a question. F2: say it again.
- The menu key, or the buttons under the list: all of these, and
  Forward.
- Typing a letter, or Control+F: the Search box.
- Alt+A, Search all chats: the same kinds from all your chats.

Control+I says what the chat is: its name and kind, what it is about,
its link, a person's phone number and birthday when you may see them,
and its members. Its buttons mute it, copy the link, add a person to
your contacts, show the groups you share, add members, and, in a group
you run, manage it. Enter on a member opens your chat with them; the
menu key has their info, their admin rights, what they may do, and
Remove.

Escape goes back one step, to where you were.


Groups, channels and people
---------------------------

Control+N has your contacts, and buttons for a new group, channel,
secret chat or contact, and for writing to a username. The main menu has
them too.

A group with topics opens as the list of its topics. The comments of a
channel's post open like a chat.

In a group or channel you run, Manage has its name, photo and link,
invite links, who wants to join, what members may do, the admins and
their rights, removed people, topics, what happened lately, and the
numbers Telegram counts.


Settings
--------

Control+comma. Your profile; your accounts; reading and playing (what is
read by itself, how messages say who sent them, the speed of voice
messages, the language to translate to); notifications; calls and voice
chats; privacy, blocked people, the two-step password, a passcode for
this window; storage, downloads and proxies; chat folders; your devices;
stickers; and the keys.


What it does not have
---------------------

- Not yet: pictures in calls, voice chats and live streams.
- Of stories: a video can't be posted from here, and live streams need
  one of Telegram's own programs.
- Not planned: paying for things (Premium, Stars, gifts), and small
  programs inside Telegram ("mini apps"). They need one of Telegram's
  own programs.


New messages
------------

- Where you are reading, a new message is read out. Alt+L switches that
  off, and on again. Each message counts as read when you are on it.
  While the window is in front, others see you online, as with every
  Telegram program.
- In another chat, you hear your sound pack's message sound and a spoken
  notice ("Message from Alice: ..." or "Book Club, from Bob: ..."), the
  way Sona's notifications sound. Muted chats and topics stay quiet, but
  a message that mentions you is said, as in every Telegram program.
- Your reminders are said too, and when a message that you scheduled was
  sent. What came while the computer was off is only counted.
- Settings, Notifications and sounds, has all of this: say new messages
  of all chats, only of private chats, or none; a sound for them; and
  mentions from muted groups, or not.
- "Do not disturb" silences them too: Sona's (sona-notify quiet on), and
  that of GNOME, KDE, MATE and Cinnamon. Calls do not ring then either.
- Sona Telegram starts when you log in (sona-telegram --background), so
  notices come while its window is closed. Closing the window keeps it
  running; Control+Q quits. Start when you log in, on the same page of
  the settings, switches that off, for you only (on Sona, also Sona
  Manager, Startup Programs).
  If you never logged in to Telegram, it stops at once at login.
- On Sona, the notices are said by your screen reader. On another Linux
  they are said by Speech Dispatcher (spd-say), in its own voice.


Privacy
-------

- TDLib's database (your login and your chats) is in
  ~/.local/share/sona-telegram, which only you can read (mode 700). More
  accounts have folders of their own in it, under accounts. When you log
  out of one, its folder is deleted.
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
                                    a real Fedora, in a hidden machine; also
                                    whether a newer version arrives there
    python3 tools/test-fedora-speech.py --rpm FILE
                                    the same on Fedora's own desktop, with
                                    Orca, and what is heard written down

The tests never connect to Telegram, nor to sonalinux.com: Sona's API ID
comes from a stand-in server on 127.0.0.1. They use a stand-in for TDLib
(tests/standin_td.py) with a made-up account and chats. It reads every
request, and checks it against Telegram's own description of what there
is to ask (tests/td_api.tl.gz); its own answers are checked the same way.

The window tests (tests/ui_*.py) use the program by keyboard, each on a
private hidden display of its own, with its own folders and D-Bus, and
stand-ins for speech and sound. They check what has the keyboard, what is
said, and what Telegram is asked for. tests/ui_test.py runs them all,
side by side; ONLY=chats,writing runs just these, and PARTS=drafts, given
to one test, only that part of it.

Without Nix: Python 3, PyGObject, GTK 3, GStreamer (base and good
plugins; for calls also the bad ones, and libnice's plugin) and TDLib's
libtdjson (1.8.70 or newer). Run
`python3 -m sona_telegram`. SONA_TELEGRAM_TDJSON names a libtdjson in
another place.

The Fedora package is packaging/fedora/sona-telegram.spec: one package
for every Fedora, made only of Python, with everything else from Fedora.
packaging/fedora/publish.sh puts a finished one on sonalinux.com/fedora,
from where the updates come.

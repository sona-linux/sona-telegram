# Plan: Fedora, Unigram's layout, and Unigram's features

Chase asked for this on December 25, 2026:

- Sona Telegram has to work on Fedora Linux, for a person who runs Fedora
  and does not want to switch away from it.
- Its layout should match Unigram, the Telegram program for Windows that
  is the gold standard with a screen reader.
- What Unigram has and Sona Telegram does not, it should get.

This file says the steps, what "done" means for each, and how far each is.
Keep it up to date, so that anybody can carry on from here.

## Rules for every step

- Layout, keys, focus and wording follow Unigram (github.com/UnigramDev/Unigram)
  as it behaves with a screen reader, and the keys of UnigramPlus, the NVDA
  add-on many blind people use with it. Take ideas from them, never code.
- Every function has a visible button or menu entry as well as its key, and
  the button says its key (Chase's rule of December 23, 2026).
- Control+Alt and the desktop's own keys are never used.
- Every request is checked against TDLib's own description (tests/tl.py), and
  sent to the real TDLib with nobody logged in, which reads it.
- Done means: unit tests, the window test by keyboard here and on Fedora
  (tools/test-fedora.py), and where speech is the point, heard with Orca on
  Fedora's own desktop (tools/test-fedora-speech.py).

## Step 1: Fedora (version 1.3.0)

Done when: one RPM builds and installs on Fedora 44 and 45 with everything it
needs from Fedora's own repositories; it starts from GNOME's overview; Orca
reads it; new messages are heard with the window closed; and it updates by
itself with Fedora's own updates.

## Step 2: Unigram's layout (version 2.0.0)

Done when a person who knows Unigram finds everything where it is there:

- Two panes side by side, one when the window is narrow. Left, in Tab order:
  menu, Search, New message, chat folders, the chats (Archived chats first),
  Chats and Settings at the bottom. Right: the chat's name (opens its
  profile), call, search, more; pinned message; the messages; Attach, the
  message box, emoji, Send or Record.
- The menu key or Shift+F10 opens the menu of a chat, a message, a folder or
  a member, with Unigram's entries.
- Unigram's keys, and UnigramPlus's.
- Focus: opening a chat goes to the first unread message, closing it goes
  back to that chat in the list.

## Step 3: messages

Formatting, links, photos, files, music, albums, captions, polls, places,
contacts, stickers, GIFs, emoji, reactions, forwarding, quoting, pinning,
selecting several, copying a link, who has seen it, scheduled and silent
messages, drafts, translation, voice messages as text, bot buttons and
commands, comments and topics.

## Step 4: people and chats

New group, channel, contact and secret chat; contacts; a profile with
everything about a chat; running a group (name, photo, permissions, admins,
removed members, invite links, join requests, recent actions).

## Step 5: settings

My profile, notifications, privacy, two-step password, devices, data and
storage, folders, language of translation, passcode lock, several accounts.

## Step 6: calls and stories

Voice calls and group voice chats need a library beside TDLib (WebRTC).
Stories: whose there are, looking at them, answering, reacting, and posting a
photo.

## Not planned

Paying for things (Premium, Stars, gifts, the wallet), and mini apps inside
the window: these open in the browser or need Telegram's own app.

## How far it is

- Step 1: done with 1.3.0 (December 25, 2026). Tested on Fedora 44 and 45,
  and heard with Orca on the desktop of Fedora 45. Since 2.2.1 it updates
  with Fedora's own updates, from https://sonalinux.com/fedora/
  (packaging/fedora/publish.sh puts new versions there, and
  tests/fedora_updates.py tries that they arrive).
  The way of a person was tried on the desktop of Fedora 45: the file from
  the README's address, opened from Files, installed with Fedora's Software
  program (Alt+I, then the password), started from the search. Orca reads
  all of it, up to the page that asks for the phone number. Later the update,
  with the same program: Download, then Restart & Update.
  Found on the way: that program can't ask about the key of a package source.
  With the dnf of the discs (5.4.1 on Fedora 44, 5.4.6 on 45) it then waits
  five minutes, or installs no updates at all, not even Fedora's own. So the
  package makes the key known itself (%posttrans in the recipe). To switch
  the check of the packages off instead is no way out: then every update asks
  for a password. Tried with the oldest and the newest dnf of both Fedoras.
- Steps 2 to 5: written, in version 2.0.0. All that the window does was
  compared with the source of TDLib 1.8.72: what counts as read, which
  messages you are told of, topics, comments, deleting. The stand-in in tests/
  behaves like it, and tests/test_model.py has the rules.
  Several accounts came with version 2.2.0: one TDLib for all of them, an
  Account (account.py) for each, and the window shows one.
- Step 6: stories are there with version 2.1.0. Left out of them: posting
  videos, Premium's stealth mode, albums of stories, live streams, and
  posting somebody else's story again. Calls are not started: they need
  tgcalls or ntgcalls beside TDLib.
- From Unigram, and not here: recording video messages, drawing on photos,
  making stickers, themes and other looks, QR code login, calls, video
  chats, gifts and paid things, mini apps, topics of a bot's chat, business
  tools.

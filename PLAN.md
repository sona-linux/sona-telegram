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

Stories: whose there are, looking at them, answering, reacting, and posting a
photo.

Voice calls, in three steps, each a version of its own:

1. The engine, with nothing to see yet. Done when two of ours talk to each
   other, directly and through a relay, a tone sent on one side is heard on
   the other, and the same works with a program that is not ours (the WebRTC
   of a browser, which is the one inside Telegram's programs), both when we
   call and when we are called.
2. Calls between two people. Done when a call can be made from a chat, its
   menu, its profile and a key; when somebody calls, it rings, the screen
   reader says who it is, and it can be answered or declined from wherever
   you are, by keyboard; and during a call there are mute, the microphone and
   the speaker to use, the four emoji by name, how long it lasts, and hanging
   up. Tested by keyboard, on Fedora, and heard with Orca and with Linda.
3. Voice chats of groups: joining, muting yourself, raising a hand, who is
   there and who speaks; and running one.

What was found out for it (December 25, 2026):

- TDLib does Telegram's part: createCall, acceptCall, discardCall, updateCall
  (with the servers, the key, the emoji, allow_p2p and custom_parameters when
  it is ready), sendCallSignalingData, updateNewCallSignalingData and
  sendCallRating. The sound is the program's own work.
- GStreamer can do that: webrtcbin, with the plugins for libnice, DTLS, SRTP,
  Opus and webrtcdsp (which takes out the echo). It adds the packages
  gstreamer1-plugins-bad-free and libnice-gstreamer1 on Fedora,
  gst-plugins-bad and libnice on Arch and in Nix. So no ready-built library
  has to be shipped, and the package stays one for every computer.
- The versions of Telegram's call library to name are 8.0.0 and 9.0.0. There
  the two programs send each other JSON: InitialSetup (ufrag, pwd,
  renomination, fingerprints with hash, setup and fingerprint),
  NegotiateChannels (exchangeId, contents with type, ssrc, ssrcGroups,
  payloadTypes and rtpExtensions), Candidates (sdpString, sdpMid,
  sdpMLineIndex), and MediaState over the data channel. It may be packed with
  gzip. Who calls says "actpass" and sends InitialSetup and NegotiateChannels
  first; the other one answers with "passive". 12.0.0 and 13.0.0 put SCTP
  under it, which is not needed.
- These messages go in packets, sealed with the call's key: SHA-256 for the
  message key and AES-256 in counter mode, much like Telegram's own messages;
  x is 128 for who calls, 136 for the other one. In a packet is a list: each
  message has a number, and the other side confirms it. What is not confirmed
  goes along with every new one, and comes again after some seconds. (One
  bare message in each packet is version 7.0.0.) See callkeys.py.
- Telegram's own relays (reflectors) are not TURN, so GStreamer does not know
  them. callrelay.py is a go-between: a port on this computer for each place
  where the other side may be. libnice ties its sockets to the network card,
  so that port can't be on 127.0.0.1.
- All of this was compared line by line with Telegram's library, the state of
  December 21, 2026 (TelegramMessenger/tgcalls, 4f025c6).
- webrtcbin does not listen to who has another certificate than the one that
  was told, but would send your voice there. So callengine.py compares the
  certificate itself, and the microphone is off until that is done
  (test_somebody_in_between).
- A side that sends no sound, like a call on hold, still says every 2.5 to 7.5
  seconds that it is there. Telegram takes a call for lost after 20 seconds
  without anything; here it is 9 for "the connection is gone" and 25 for the
  end.
- Programs that announce only 4.0.0, like Telegram in a web browser, can't be
  called with this. Telegram says so when you try.

And for voice chats (December 26, 2026; TDLib's GroupCallManager.cpp, and
GroupInstanceCustomImpl.cpp of tgcalls):

- One line goes to Telegram's server, which hands on the sound of everybody,
  each with a number of its own (SSRC); TDLib says whose it is. We say ufrag,
  pwd, ssrc and fingerprint in JSON (joinVideoChat), and it answers with the
  same and its addresses. The server is ICE-lite and begins the encryption.
- webrtcbin takes all of them on one audio line, a pad for each number, though
  only one was agreed on. While the microphone is off nothing is sent, and each
  packet says how loud it is, as the server chooses by that whom to hand on.
- The answer {"stream": true} means that there are no single voices, but one
  stream in parts of a second: with many listeners (Telegram says from about 30
  on in channels, and from about 1000 in groups), or when somebody sends with
  another program ("rtmp"). See below.
- TDLib tells of the people one after the other when you come in, and says
  loaded_all_participants only after loadGroupCallParticipants found no more.
- GStreamer's receiver stops for good when anything behind it fails, and still
  calls itself connected: then nobody is heard any more. So only sound that was
  agreed on gets in (packet() in callaudio.py; Telegram's own program does the
  same). Who leaves is silent at once, but taken apart only when nothing more
  came from them for five seconds. Each voice asks the mixer for a place of its
  own. And an error from inside webrtcbin counts as a lost connection.
- libnice hands on lists of packets since 0.1.23 (November 2025), and single ones
  before that.
- When Python holds on to a pad of webrtcbin, there is a circle through C that
  nobody takes apart: threads and open files stay behind. So stop() lets go of
  everything (test_nothing_is_left).

And how the sound gets to the ear (December 26, 2026; found on the desktop of
Fedora 45, in calls, voice chats and streams):

- PipeWire throws away, without a word, what comes too late for its next block
  of sound. GStreamer's speaker by itself wants each sound to be heard at a
  certain time, and sets itself right by what the sound card says. So with a
  long way from there to the ear nothing was heard (headphones by Bluetooth need
  a quarter of a second), and there were gaps on a busy computer.
- So in callaudio.py the way does not count: the system's clock, slave-method
  none, and a queue before the speaker. Each sound is played a fixed time after
  its own: plan(). In it are how late a packet may be, what the mixer needs, a
  reserve for a busy computer, and what the sound system takes at once. The
  pipeline gets it as its latency. So nothing moves when somebody comes or goes.
- The mixer waits for everybody until the last moment. When somebody turns off
  their microphone, nothing comes from them any more, and then all the others are
  as late as a packet may be. So it says nothing how much sound waits just now;
  what counts is how much time would be left then: left(). enough() looks at that
  ten times a second. A speaker does not begin at once: so it sets ts-offset
  exactly, but only as long as nobody is heard. Later it changes that only when it
  must: the clock of a sound card is always a little faster or slower than ours.
  (render-delay is no help: it is for the other parts, not for the one that it is
  set on. A larger buffer makes the way longer, too.)
- opusdec with use-inband-fec always waits for the next packet, and plans 120
  milliseconds for that. It is right to: Telegram's own programs send 60 in each,
  and 120 in a voice chat. So we don't use it: that would make every answer in a
  talk come later. What is lost is filled in by the decoder.
- What GStreamer calls silence (GAP) does not go to the speaker at all. So
  something else runs all the time: a tone so quiet that all of it is zero.
- What takes out the echo (webrtcdsp) has to get the sound of the others before
  it is heard: so the queue comes after webrtcechoprobe. It finds an echo that
  is up to 250 milliseconds later than it was told, but never an earlier one; so
  it is told how late the sound really is (enough() in Audio). Whenever it is
  told, it begins anew, and for some seconds they can hear themselves: so that
  happens once, before anybody speaks, and later only when it has to. It is made
  for voices: a steady tone it may take out.
- To try that in a hidden machine: "pactl set-port-latency-offset" makes the way
  of a card as long as you like. The walk with Orca does it.

And for those that come as one stream (December 26, 2026; the page
core.telegram.org/api/group-calls, StreamingMediaContext.cpp,
AudioStreamingPartInternal.cpp and VideoStreamingPart.cpp of tgcalls):

- You join as always. Who may speak gets the usual answer: Telegram's own
  programs join once more when that changes while they hear a stream. So do we,
  once (in_anew() in voicechat.py).
- The parts are fetched with getGroupCallStreamSegment, one after the other: a
  second each (scale 0), at whole seconds of Telegram's time. TDLib knows that
  time: getOption unix_time. It begins two seconds before the present; so much
  is there, or asked for, all the time; and three parts have to be there before
  anything is heard, also when it ran dry. "TIME_TOO_BIG" means that a part is
  not there yet: ask again after a tenth of a second. After
  "GROUPCALL_JOIN_MISSING" you have to join anew.
- A part is an Ogg file with Opus (channel mapping family 255, up to 8
  channels, one for each voice). The comment TG_META says whose a channel is:
  base64 of numbers of 32 bits, how many channels and how many entries, then
  for each its time in hundredths of a second, the channel, and the SSRC.
- When somebody sends with another program (is_rtmp_stream), it is one channel
  with the number 1 in the quality "full": some words (magic number 0xA12E810D),
  and then an MP4 file with picture and sound. getGroupCallStreams says where
  it is at the moment; without an answer, nobody sends.
- What owners need for such a program: getVideoChatRtmpUrl, and
  replaceVideoChatRtmpUrl for a new key.
- In GStreamer: a source that calls itself "live" but has nothing in store
  makes the mixer wait for ever, and nobody is heard any more, as soon as one
  voice pauses. So the sources of a stream are not live, and what is missing is
  marked (DISCONT). One Opus decoder takes all 8 channels, and is kept from
  part to part; a click would be heard otherwise.
- When the server disappears without a word, that is noticed after about 30
  seconds.
- Group calls that belong to no chat are encrypted between their members
  (joinGroupCall, encryptGroupCallData): something of its own.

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
  posting somebody else's story again.
  Calls between two people are there with version 2.3.0: the first two of the
  three steps. callengine.py is the sound, callsetup.py, callkeys.py and
  callrelay.py what the two programs say to each other and how it gets there,
  calls.py what becomes of a call, callwindow.py and callpages.py what you
  see. Tested between two of our own, with Chromium's WebRTC in both roles
  (tests/browser), by keyboard, and on the desktop of Fedora 45 with Orca,
  where two programs talked with real sound and both were understood. Not
  tested: with one of Telegram's own programs, and through its real relays.
  Voice chats of groups, and live streams of channels, are there with version
  2.4.0, the third step. voiceengine.py is the sound, voicesetup.py what we and
  the server tell each other, voicechat.py what becomes of it, voicewindow.py
  and voicepages.py what you see. Tested with three of our own and with
  Chromium's WebRTC, through a stand-in for Telegram's server
  (tests/standin_sfu.py), with Linda in a hidden Sona, and with Orca on the
  desktop of Fedora 45. Not tested: with Telegram's real server.
  Those that come as one stream are there with version 2.5.0: streamparts.py
  reads the parts, voicestream.py fetches and plays them. Tested with parts
  made here (tests/standin_stream.py). Left out: pictures.
- From Unigram, and not here: recording video messages, drawing on photos,
  making stickers, themes and other looks, QR code login, pictures in calls
  and voice chats, group calls without a group, gifts and paid things, mini
  apps, topics of a bot's chat, business tools.

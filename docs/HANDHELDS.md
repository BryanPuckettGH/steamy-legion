# Handhelds

Steamy Legion was made on an original Legion Go. It now recognizes other handhelds too, and shows only the controls that work there.

**Only the Legion Go was ever tried for real.** For the others, everything comes from the Linux drivers, from SteamOS's own settings program and from what owners and other makers measured, and it was tested on pretend versions of them. If you own one, [tell us how it went](https://github.com/BryanPuckettGH/steamy-legion/issues/new?template=handheld.yml). It takes two minutes, and this table gets better.

## Fan and power

| Handheld | Model | Indie / Mid-size / AAA / Full | Your own watts | Fan | Tried for real |
|---|---|---|---|---|---|
| **Legion Go** | 83E1 | 8 / 15 / 20 / 30 W | 5 to 41 | All of it, checked against the measured speed | **Yes** |
| Legion Go 2 | 83N0, 83N1 | about 8 / 16 / 20 / 35 W | yes | Lenovo's own, or yours after the [fan test](#the-fan-test) | Not yet |
| Legion Go S | 83L3, 83N6, 83Q2, 83Q3 | about 10 / 15 / 25 / 40 W | yes | Lenovo's own, or yours after the [fan test](#the-fan-test) | Not yet |
| ROG Ally | RC71L | about 10 / 15 / 25 W | yes | ASUS's own, or cooler | Not yet |
| ROG Ally X | RC72LA | about 13 / 17 / 25 W | yes | ASUS's own, or cooler | Not yet |
| ROG Xbox Ally X | RC73XA | about 13 / 17 / 25 / 35 W | yes | ASUS's own, or cooler | Not yet |
| ROG Xbox Ally X20 | RC74XA | about 13 / 18 / 25 W | no, one owner saw it ignore them | ASUS's own, or cooler | Not yet |
| ROG Xbox Ally | RC73YA | 6 / 15 / 20 W | 4 to 20 | ASUS's own, or cooler | Not yet |
| Steam Deck LCD | Jupiter | 6 / 10 / 15 W | 3 to 15 | Valve's own, or cooler after the [fan test](#the-fan-test) | Not yet |
| Steam Deck OLED | Galileo | 6 / 10 / 15 W | 3 to 15 | Valve's own, or cooler after the [fan test](#the-fan-test) | Not yet |
| MSI Claw A1M, 7 AI+, 8 AI+, A8, 8 EX AI+ | MS-1T41, MS-1T42, MS-1T52, MS-1T8K, MS-1T91 | MSI's three modes. MSI does not say how many watts | no, the device ignores them | MSI's own, or cooler | Not yet |
| Zotac Zone | G0A1W, G1A1W | 8 / 15 / 22 / 28 W | yes | Zotac's own | Not yet |

"About" means that the maker's mode decides. Those numbers come from owners who measured them, or from the maker. In your own app you see what your handheld says, where it can tell.

**What else works on all of them:** other settings on battery and plugged in, choices per game, the almost empty battery, the heat warning, temperature history, graphics and processor, Kid Mode, backups. The charge limit works where Linux has one.

## The fan test

For the Steam Deck, the Legion Go 2 and the Legion Go S. New, and only tried on pretend ones so far. Until the test has passed on your own handheld, the app only shows the fan there.

It asks for two speeds, one after the other, and measures whether the fan gets there. A write that worked proves nothing, only a fan that turned. Then it puts everything back and checks that. It starts only when you press the button, with no game open, at 65°C or less, and it stops at once when it gets too warm, when a temperature cannot be read, when the charger goes in or out, or when you press Stop.

| Way | Used on | What it does | When the app is gone |
|---|---|---|---|
| Valve's own fan program with a higher minimum | Steam Deck | Valve's program goes on deciding. The fan is only ever faster than it wants, never slower | After seven seconds Valve's speeds count again |
| Lenovo's own speed table | Legion Go S first, Legion Go 2 second | Ten speeds, from 10 to 100°C, none of them below the one Lenovo starts from. The fan chip goes on steering by temperature with it | The fan still gets faster when it is hot. The old table goes back when the app starts again, or when the handheld was off |
| A wanted speed for the fan chip | Legion Go 2 first, Legion Go S second | A small program outside of Decky steers, with a least speed for each temperature | That program gives the fan back by itself, also before sleep, and also when it is killed |

- **It has to recognize the place first.** Where Lenovo keeps its fan controls is read from the description in your own BIOS, and what is found there has to agree with what Linux says. If anything does not fit, that way is left out.
- **The app remembers which way worked**, together with the version of your BIOS. After a BIOS update the test is needed again, and also when the fan does not follow twice in one day.
- **Cooler, not quieter.** On a Steam Deck and with Lenovo's table the fan can only get faster. Only with the third way can your own speeds be slower than Lenovo's.
- **If something cannot be put back**, the app says so. Then turn the handheld off, and on again. A restart may not be enough, because the fan chip stays awake during one.
- **What nobody can cover:** if the whole handheld freezes while the third way steers, the fan keeps the last speed it was told. Hold the power button until it is off.
- **It changes no file of SteamOS.** Everything it needs is kept in memory, below `/run`, and is gone after a restart.

## Temperatures and battery only

These are recognized, but their Linux drivers have no switch for the watts, and Steamy Legion only uses such switches: GPD Win 3, Win 4, Win 5, Win Mini and Win Max 2, AYANEO, AOKZOE, ONEXPLAYER and OneXFly, AYN Loki. You get the temperatures, the warnings, the charge limit where there is one, and the graphics and processor settings. [SimpleDeckyTDP](https://github.com/aarron-lee/SimpleDeckyTDP) can set the watts on many of them.

On a handheld that is not in these lists, Steamy Legion changes nothing at all. It shows the temperatures and can save a report.

## When the app shows the wrong handheld

It reads the name that the BIOS gives. If somebody changed that, or if your handheld is new, press **Pick your handheld** (at the top, or under Advanced, "Your handheld") and take yours from the list. "Let the app find out" brings back the automatic way.

- Everything is switched off first, so nothing you chose for another handheld is used on this one.
- The app still only sets what it finds on the device. If nothing of the picked one is there, it says so and shows the temperatures.
- The fan of a Legion Go or a Steam Deck is only steered, or tested, when the BIOS itself says that it is one. The same place in a fan chip means something else on other handhelds.

## What to expect

- **Quieter is not a promise.** On most handhelds the maker decides how slowly the fan turns. On a ROG Ally or an MSI Claw, Automatic is usually the quietest, and the other choices are there to keep it cooler. If your own speeds turn out louder than Automatic, the app tells you. From 80°C they always run at a safe speed, about two thirds of full speed or more, whatever you picked.
- **Legion Go S with your own watts.** The fan is louder then: one owner measured 3,390 RPM with own watts and 3,100 RPM in Lenovo's Balanced mode, both at about 21 W. The choices by game use Lenovo's modes.
- **Low battery.** At about 20% a Legion Go 2 or Legion Go S holds the watts itself. The app says so and waits.
- **Steam Deck.** While games download with the screen off, SteamOS keeps the watts very low and the fan slow. Steamy Legion writes nothing then.
- **Steam's own slider.** Leave the TDP limit in Steam's performance menu off while Steamy Legion sets the power. Two apps that set the same thing disagree.
- **ROG Ally after sleep.** Owners report two faults: a fan at full speed although it is cool, and a handheld that stays at a few watts. The app tries to end both, and tells you when it cannot. Nothing of this is tried on a real one yet. With Off it does nothing.
- **ROG Ally that stops charging at 80%.** SteamOS writes a 0 when Steam's charge limit is off, and an Ally takes that as about 80%. When the app sees it, a switch appears under Battery and alerts: Always charge to 100%.

## How a handheld gets a "Yes"

One owner tries it and sends the report from **Help**. The report says which model it is, which controls exist, what was asked and what was measured. No serial number, no names and no games are in it. Then the numbers above are checked, and the note in the app goes away for everyone with that model.

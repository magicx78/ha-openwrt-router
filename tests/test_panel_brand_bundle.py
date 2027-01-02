"""test_panel_brand_bundle.py — the committed panel bundle carries the IoT OWL brand.

CI runs no ``npm test``, so the frontend tests that caught the first build of
PR #94 (tokens minified to ``:root{``, left unscoped, panel without its brand)
never ran there. These checks read the committed bundle itself:

  * the brand tokens sit on ``.owl-scope`` (the panel element), none on ``:root``
  * the bundle references the integration's own font folder, and every woff2
    it names is shipped there with a matching SHA256SUMS entry
  * no font or stylesheet comes from another host (CDN)
  * ``_PANEL_VERSION`` changes with the bundle: the pair bundle sha256 ↔ panel
    version is pinned, so a rebuild without a new version fails

``OWL_BRAND_BUNDLE`` may point at another bundle file (to check an old build).
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "custom_components" / "openwrt_router" / "frontend"
BUNDLE = Path(
    os.environ.get("OWL_BRAND_BUNDLE", FRONTEND / "dist" / "topology-bundle.js")
)
BRAND = FRONTEND / "owl-brand"
PANEL_PY = ROOT / "custom_components" / "openwrt_router" / "topology_panel.py"

# bundle sha256 → _PANEL_VERSION it shipped with. A rebuilt bundle needs a new
# line here AND a new, never shipped _PANEL_VERSION (browsers keep the old
# bundle otherwise); versions must stay unique.
BUNDLE_VERSIONS = {
    "2ba6a5c8f5929d51061095313db63d6106d2b5e86719406a0fc2b08c9ea1059b": "20261130-owl1",
    "97b181e82359876a77b4dca81c9d6cc25a7c9c0ac9d51f8b707c7cf993ba21e4": "20261130-owl2",
    "5c8fcb2aa459e2e5b26b2bff9aed683852916dd6f1b9ca175d309f305bca7959": "20261130-owl3",
    "7b1e8dcad17d2b905dd63a78db328c639b502a5bb0b0691505087fa3806e88c7": "20261130-switch6",
    "dd815e2576ce31bff762f27b0577648abdad9f381f88dfcc15a3926e23c603aa": "20261201-devsvg1",
    # 1.57.0: port assignment from the switch's MAC table (plan 2026-12-04 P6)
    "c7dd5be961e173e2e03cdbe2e83af69401b2bc610b72fb1e2fd80cc6146aebf2": "20261204-fdb1",
    # 1.57.2: phone layout up to 480 px, port assignment list on the switch card
    "82e578a6acbea9350b40e598521ce07f9869ab683a9f0f3b905792e34c5fe56b": "20261205-mobile-ports1",
    # 1.58.1: panel height minus HA's safe-area insets (phone tab bar), no minimap on phones
    "caa47162b843fde33063e583608a3612cbf40ccbd866bba1d8e71cf12c0d9672": "20261205-safearea1",
    # panel fixes of the browser check 2026-12-06 (status bar wraps, wiring table
    # scrolls, ten phone tabs fit, device rows wrap, Self-Healing texts)
    "c3dac14ecb41f46a37718d6423c4a5451273f03acddbe6411974dd1178b0a464": "20261206-mobilefix1",
    # router card after the owner's picture, cables jack to jack, draggable routers
    "6792064b530f21c991663461496ca8dee362e940763bf1a5ba78989ed8c82748": "20261206-routercard1",
    # German texts for why a plan's preflight is unknown (no_facts_source,
    # facts_failed, source_error)
    "69084c8151da88f0117546f8884fff3c909c6725b7e811070881fdf41ce732c3": "20261206-shtexts1",
    # Time Machine title for the presses' own audit module (self_healing_manual)
    "746b259911c2d51a56f769022bcb3501a56e438f664478edb1f407c0a41e9bbf": "20261206-c2f-audit1",
    # router card: only sockets as ports (no Wi-Fi, tunnel, DSA conduit), short VLAN line
    # … plus port byte counters through the adapter (activity LED)
    "73f870d4a34a0ab20ab15e3aae1db487ffe6b3d64b45703ec895aa5982b3557f": "20261206-routerports2",
    # German texts for the C2-D1 reason codes (execution path, switched off)
    "ed981edf1cafe5f4f65d11ec063edfbeb8484f0fd5d3250feef3955d163314d6": "20261206-c2d1-texts1",
    # German texts for the C2-D2 reason codes (approval confirmation, verification)
    "1b3b4094d80d0a107073a2171d1eb1ee1ffbf2412fb7289717dc6b61f2d5904f": "20261206-c2d2-verify1",
    "4d51e0057785a5ffe6dac5c6e3b02e1dfe3142d85078f915b725bc1933a31cf0": "20261206-c2e-routes1",
    "a97945e19e5550bb48cf25ccb983b107112a42bc255c8eb3add0d717f0bf2a11": "20261206-c2-gate1",
    "70f3336e79ed2cb6884c0772975b7948afe419f7658695fad30ea695aa55da4f": "20261206-uplinks2",
    # C2-G: Self-Healing tab with mode, approval and confirmation dialog (behind the latch)
    "fd4ee9d4b5f363f5fc7f1054f11b477f944d04b149ccb307d4257943357d65cc": "20261206-c2g-tab1",
    # 1.59.3: switch gateway edge from both MAC tables ("abgeleitet", hints)
    "124d38b40dc0ba92198d37264177cdad79fe36ec39fd2fc534191f264b1ee78f": "20261206-swedge1",
    "23ff709e08c50d5c767d7edf8057984de9caeb3395a37c78240ea6db6952b080": "20261206-swedge2",
    # C2-H: admin steps (breaker, holds, cancel, escalate, stuck), approval blocked anyway
    "68b5c7825707208a6d16f369b04bec9775166c1c1b625905df38a0341f67d75f": "20261206-c2h-tab2",
    # C2-H review: no approval without a plan, breaker parts as model tokens
    "25eac8de91b82728351afe49f44378a3c325d1a4be781fbab2558e0012999087": "20261206-c2h-tab3",
    "80311fdf60e42d42d5d64f41767f0247d87c78a2590b431ff19797d4a5b0e0b4": "20261206-compare-sleep",
    # Self-Healing: one confirmation per disabled neighbour (docs 18.10)
    "ac571a205b45cab149b3fdaa988241d8ffde6fecc074fc6b0f2358d8267df79c": "20261206-heal-neighbours",
    # review of that fix: unreachable routers, the stop when the set changed
    "4c66271881da1c520a43be2f7173ed8cb5f6114e6d170b531117497c66b65386": "20261206-heal-neighbours-2",
    # second review: a neighbour that blocks stops the call at the gate
    "d9482d79c098b49c90da5bfcbf806e343422f83aa281f701c4d4198cfccad098": "20261206-heal-neighbours-3",
    # routers that might hang behind the target, confirmed by name (docs 18.12)
    "2880375d2b9c81bd23f6723fcc0b838f3fd972645d85ea74c9b75feee83b3d72": "20261207-heal-placement-1",
    # Self-Healing: why the first preflight blocked, the tab follows the preflight
    "cadf7cc5446955154bae77a62a67fad84555eb827036852952d6fb9c8a3b9965": "20261207-heal-info-uplink-1",
    # Self-Healing 1.59.10: a refused preflight shows why (de/en)
    "efe01472a4429f9c5a0880a53b50c626cee7151288b40d9ef294e15553759fd0": "20261208-heal-refusal-notice-2",
    # 1.59.11: phone tab bar and Enterprise sub-tabs show they scroll, active tab in view
    "363b21b89ce4bc885a720bbe66241f5ba6f46e2db892d9ab429f4ee512d64517": "20261221-mobile-tabbar-1",
    # 1.59.12: WiFi Intelligence "Kanalplan" (avoidable/unavoidable, suggestion)
    "9f4352ae0689cc0fbfeb0cdccf22672d03b5c70962d7ddb40e0bd6f55e3a928e": "20261221-channelplan-1",
    # 1.59.13: Kanalplan pairs resolved/remaining, glide/width rests of #158, "Aus"
    "5fc1b1317898cb3fff6d5c4efef702819937dd2842f3487d03b91d9bfd441fbd": "20261221-consistent-1",
    # 1.59.14: Self-Healing display, one problem count, fleet maintenance titles
    "162c6b92829aa9ea6b8ef6b07ab88df9db018f79328ca3b39cda4e9a48e7c5f5": "20261227-release-1",
    # look through the real panel 1.59.14: device rows, client filter, down/up, German kinds
    "786f02d1bd50b5c9dc1c9389d87bff4ccca8d9491945c53f3812c97f3705c26e": "20261227-panelcheck-1",
    # view "Einfach" and the switch to "Experte"
    "c24391e3f3d887f066fc3e8766288f51dba34f360effea2b0804b1aaddbdc59c": "20261227-simpleview-1",
    # "Kein Internet" only after a ping was tried
    "16d88ba006c29649bf0ac289e071f9ce8c3c0ef8dadad3aed8ddc32c0b32e08e": "20261227-simpleview-2",
    # guest Wi-Fi with QR code in the view "Einfach"
    "7989bf9cd0fbdf7ac248c194828cc547a4ec40faf00e5b9a4ed36e8a9dc82831": "20261227-guestwifi-1",
    # 1.61.0: glossary, guest Wi-Fi, internet log and weekly report together
    "62b361f52c067b254ffc650c0106b1ba2957cac31dd8809b798afbd36c5fdfed": "20261227-bundle161-1",
    "1362ef29b4620906b33cae174a39c36f2b4b348c7ccd2acd278f3b910aa02ad5": "20261227-browsertest-1",
    # internet usage: card in "Einfach", assessment on top of Traffic Analytics
    "91d48143c5f3f3a7105c5363cc6bc010b3edc6d5b946f3f603a13a25c33a2d9c": "20261227-usage-1",
    # display fixes of the 1.61.0 browser test and internet usage together
    "a91ae54bb073587b4aead361034fb44e2bb3f7e09713c9a3451d8a4eb0ecbe29": "20261227-usage-2",
    # self-healing: one choice, dry run of the automatic (docs/self-healing.md section 19)
    "3b84cf1b663c67690b17974043ab255fee91ef13a1adc261282205e7439befe8": "20261227-heal19-1",
    # display fixes, internet usage and self-healing together
    "f3a6e272a6f0b5828d39719fcc74347596f90be442f79647ff7f4a0e8c1619a2": "20261227-heal19-2",
    # manufacturer for devices without a name, private addresses explained
    "9e696097c1527d26a7d4c0568c74bd6f04b4934033ff28628d661030ab3bd791": "20261227-vendor1",
    # all of the above together
    "6f8a04ad7e22e73e313326bf501bdc2d2970d97828bafa061a3f0e26c084917c": "20261227-vendor2",
    # fleet Wi-Fi tuning: card in "Einfach", tab "WLAN-Abstimmung"
    "a0a71e40b73baa9bd5250b52dadc7d2a012ec5f4d3be56209af9abfa99d5ee60": "20261227-wifitune-1",
    # fleet Wi-Fi tuning: measured overlaps, width, power, roaming
    "3aa0e14b253dcf514077699b0d5e9b41451f4652f61b795b7d716e7e3d6b00b9": "20261227-wifitune-2",
    # 1.62.0: all parts of the release together
    "0971ee7f2868aabb0974dec14461c937233c72637de857bdd15a786c51715072": "20261227-bundle162-1",
    # 1.63.0: device records, port openings, VPN status, new option labels
    "0943fc80eb6feaf604e85b3324dcf15cbd5ae898d703e7b5934fc625fcadc9a5": "20261227-bundle163-1",
    # router names instead of ids, readable evidence, alerts for access points, fit view
    "6688a94cf3766a28a2440306a0edf7a06258c693543258f4b0200ae8136f5ad3": "20261227-names3",
    # 1.64.0: security card, router backups, wake a device, tests from the router
    "e8a7149d6bddde570de6ffd37db2e1fd8695c8c05313b3be207f77f2fbab7253": "20261227-bundle164-1",
    # 1.65.0: readable at phone width, time machine from the map, pause and updates (locked)
    "3b8b11554fa82992cff8670fc7bb95fec8e42790f6a695939a3121073fc8c396": "20261227-bundle165-1",
    # port rates, "I know this device", silent next hop
    "601e52684962cf5c4bd76d4386302b5dec0bbeafcc820e8bb5b336727aeeb7d1": "20261227-know2",
    # router positions for everyone, channel plan with the allowed channels
    "2417aa5062fad97ff11ed94dae3f72809e48176ca8ed3252640a84e19288e893": "20261227-layout1",
    # router updates: the first real run, one router, with a backup
    "b6ee4721d88125578700ce395b9f4835e1ff55ce68c6125fd7cbc3083beba9a7": "20261227-fwtrial1",
    # long rows of a cable tooltip wrap
    "b0e9eaa7e7a2921a748b061ec13be8512180406b649a0f42ce1d5c2c33459b25": "20261227-names1",
    # 1.66.0: both together
    "0178b8ac00907f378200192e1025f1e8e97bbc02bfe95b1a44debc5ca2a41153": "20261227-bundle166-1",
    # the panel in English too: from here on the hash covers loader, German and
    # English bundle together
    "a1fbde5389e833c63052ee354614b953695d23b26d910ac4548247b9c13b54b3": "20261227-english3",
    # 1.67.0: package 7, owut button and panel card together
    "fdfbf29410fea159584c5a87545c59c887efba9513e1bc834c9c7a0ee781d7e6": "20261227-bundle167-1",
    # details: "no" is neutral where the stage does not apply
    "7680fc192f00b896a5771499f0bdcc092ce34dd5ee6f0bb21936feb9bf145fcf": "20261227-idle1",
    # automatic channel choice: switch, state and last runs
    "0beb12c07a1fe158440adbecbf857059698d43c180e5efcc52244f910d30277a": "20261227-autochannel-1",
    "85da4f63f8a1b49ffabaa0908a8219620c9cc718a60cfe180229fdd7616f02d2": "20261228-healtrial1",
    # both together, 1.68.0
    "de1624e884746506d907b507a3a6ac55c1eb142b332b6dbc3cedc84e82266ee8": "20261227-bundle168-1",
    # automatic channel choice: 160 to 80 MHz as a step of its own
    "5666cd7fee1879ba1c4199c59c83ebf6131b930ea8d6986ed816f7ea37dc9158": "20261227-autowidth-1",
    # automatic channel choice: reason "channel outside the automatic"
    "565eaa86b1b441c931a1f6a299d0ee74ca796e5e14ec511c6e9da134784492bf": "20261228-autotargets-1",
    # remote access: VPN, DynDNS and port openings can be switched
    "cb90d6b50626e04d22b007091938f467287d4dd0664b5c3756d2253488e5054a": "20261228-remote-1",
    # remote access: open for some hours only, does the DDNS name point home
    "25fe40394369cf5e9fa8135e0fcc5c0692b8e6974918cc70ca2ae8d63f21df6e": "20261228-remote-2",
    # 1.71.0: night rest, placement, best router, Wi-Fi password, internet help
    "b9b89298c6dd2f52f991a2c95ebb3f7c4b13f399d89b8ed9b96ddbd2afd74798": "20261228-r171-1",
    # a new device for the VPN with a QR code
    "b8e7a46df03e8153530ba5ce5139f65ce838ddda2ad15bea3be3695d3aec5dbb": "20261228-vpndevice-2",
    # browser check of 1.72.0: wrong and unclear texts
    "dd43adf5fe001d4c9e798c82004055b65d31f9edc32064cc88f834f24588c416": "20261228-paneltest-1",
    "dbb0a11c8150ef76b31460079b9a2b9736a83076d73a40466a9e0d8085d265f7": "20261228-todo9-2",
    # 1.73.0: all of it together
    "80c35d625a0d856c2c036f0630e97a62664e49fea5a03919fd59d21f0c5ec75f": "20261228-r173-1",
    # 1.74.0: all of it together
    "b87e858570ba56ddd4848e92977709e6c9f35e14017fbfaaf094dc8b0be8008f": "20261228-r174-1",
    # 1.75.0: all parts of the release together
    "ac77e45a071b1bdd8254457527af1a313e4fb0b921d3e1316ee006cdc00769d9": "20261228-r175-1",
    # DHCP: two false alarms
    "4a220ba758af55dc838f591b9b18414a77275f87b8c5ed7c8b44774b130a8511": "20261228-dhcpfix-1",
    "bb548893d86dac41e12df0f66a1f4e49dd7990c2342680d039064418f8e22331": "20261228-fwline-3",
    # 1.76.0: all parts of the release together
    "d438cd8788e3bb39b47aeeab4ff9edd1a06f46c6a5182beb40e4302d0b1bd6d6": "20261228-r176-1",
    # DHCP: fixed addresses released, two false alarms, on top of 1.76.0
    "2b1874ce105cbb956b8ab007d436b367595f0618f1c9c48e6d5d430c1a312be0": "20261228-dhcpfix-2",
    # 1.77.0: all parts of the release together
    "5731d33351078d6c86f1211d831b3ff83a3d8fc88ffe636dea13d6c2ca7ea601": "20261228-r177-1",
    # no router answers: the page says so
    "3f3a389106b9627b331401ec83f7dc78891f22171a0822e594bb2d9ecc57adc7": "20261228-rr2-2",
    # walk with a phone: goes on after a reload, no Wi-Fi is a result
    "089a0df8253c46b9d79fc5a7c80b5b654b48c688562e70a187fdaf88210f77f9": "20261228-walk-3",
    # DHCP: better advice for an address used by another device
    "cd92b8f6bad95aaf37b5fe1a37fa063f2c0e58e805007757ef97694f220015a5": "20261228-dhcptext-1",
    # 1.79.0: all parts of the release together
    "3e762bdaba047d1c2c0d703b8d00b607bcbabe664b0c8251510cb5bb33d7f4f0": "20261228-r179-1",
    "208919e85f1a52d0d88a334a1a193d72e9279c97c2a5d7f9d1d718f3169e95cd": "20261228-look-2",
    # after 1.80.0: equal buttons, long names on a phone
    "50c33c4896f569f67e6eefd9cd0b6b727dfc1f4eb6c0c5456b2e45a520e149a1": "20261228-look-4",
    # roaming check per Wi-Fi network in the Wi-Fi tuning (both views)
    "1c04538209fe073f8bace1cf44c9313f87e574c46405540b5e3241f0e14c438c": "20261228-roaming-1",
    # real CPU use instead of the load average
    "4184c143a601f2b6a53e43d54f1cca5dfd663f0b939f1bbc414556c8c2a5b01f": "20261228-cpu-1",
    # both together (1.82.0)
    "a877448dfac4394f30b831b902a43fd3fc15be9d8b1cc8e412756b2706dfc024": "20261228-roaming-cpu-1",
    # buttons and switches in the size from before 1.80.0
    "56957856b7fee9b0aeb877eb4fac50bcbcef6bffa8788b62aa2fb4c7cb29dc1e": "20261229-size-2",
    # pink for final actions, room between two buttons
    "5e7c06b8eaff104d9bdf7fd0b50e8d8ee877d836cdcc684306c95d82f017a78e": "20261229-size-3",
    # walk with a phone: speed, answer time, before and after
    "e5e11cbe6f2793f27e6e6c525929dd3a85a3997271fbbe736b455cce4c22f938": "20261229-tempo-2",
    # with the exact reason for a capped security rating (1.83.0)
    "a577619f29cf346f08f762caf1587cc4bf3ea0fc91a9fefb4d8a2cc37e059ee9": "20261229-walk-1",
    # Lists of the expert view work from the keyboard
    "d2cf4ac668aab9794ff48b7f8dda6b62b061585062a4620a18b6fe06a48b5894": "20261230-keys-1",
    # one wording for failed requests (plainError.ts), no raw error when the panel loads
    "26518977b91b540b71903c937d55af767af69dbe1e370c0b945281ef10882fd6": "20261230-plainerror-3",
    # Einfach: WLAN, Aufgaben, Sprung zu Experte, Fachwörter
    "9cba4354c707d3b78fb4ceb95ea7f242baca5dfc07543242b3cb2a67bb219caf": "20261230-simple-1",
    # Schritte 9 und 10: Handy, Sortieren, CSV
    "8a395c85be92f8574a255f81d3ccb5e1174949f1df1a135e08e118f9ffdfb3dd": "20261230-phone-2",
    # one vocabulary for running actions, reads give up after 90 s
    "be856fa03f7d6a891a320a64282b766d592053c2dc16a56fcb0659f124352535": "20261230-action-1",
    # Protokoll: Meldungen, Zeitreise, Was ist passiert?
    "169a6a6a9461b8bd104e94bb9758115c5a540337afab2eb99d967ad876de89cb": "20261230-log-1",
    # status messages say only what is measured (docs/status-claims.md)
    "9fb4082e0d38e0062e0f11cecc10559c2c3058498059ea7c3e82f17020491feb": "20261230-status-5",
    # Q4: a network that is off shows "aus"; a line reported as down is critical
    "500521363b3ea952df890c763e58a908e9ea01f7ad63040aa92eee686fbb072e": "20261231-q4-status-1",
    # Q6: a second tap sends no second order (rooms), a double click answers no unread question (new devices)
    "317497f17f499b1e1be00538c2656d3a1396287fe5be8927385d46623a415bb7": "20261231-q6-taps-1",
    # "nicht gespeichert": plain words when the disk refuses a record (HA 2027.1)
    "150d23c371bdc9bed6c2788e3e9d871e369ac325d0ac772be9cfbd3c04c7958c": "20261231-notstored-1",
    # quality phase Q8 to Q14: log consent, wifi_starting, latest read, "unclear", read limits
    "9aac4a977c9b2af3bfa07bab2ff7dca05dca403938d72683f55a578f1775e43d": "20270101-q8q14-1",
    # rest of Q11: five more lists with one read at a time, "unclear" in cards with their own state, keyboard in two questions
    "717c469d8cbfe80f51cb2544e60b9ff169dd50b5a0dc13f0f586a9ffd9cd2f6e": "20270101-q8q14-2",
    # a refused order in the Wi-Fi tuning view is an alert (read out, not only shown)
    "52f012b8431fb35b0f275e05b66585de908409b59f4019868fa198ef6e11d313": "20270101-q12-rest-1",
    "8583a4da11a774c09d3fc103e5beea9d01add9b61f395ee77add8ed29001eeca": "20270101-erweiterungen-1",
    # corrections after the independent check of 1.87.0: old answers after a switch, shared outage only with evidence, line from 90 %
    "52f342b561fbd758a7fc8897f7585186a3af57e73b367449d725cb8afa0594e5": "20270101-korrektur-1",
    # a quick second tap meant for what is gone does nothing; the focus stays in the dialogs of the configuration
    "95b28f6f5bfc8c144d857daffb1d75256a44d3065ce58af49a0a7bd337552f8f": "20270101-tippen-1",
    # repo check of 2027-01-02: Tab stays in the dialogs, every "back up now" waits, log texts
    "353df9288f5d307e44d04833bb31e830ee55604b0ed5b72f1f8f26691d3681ef": "20270102-repocheck-1",
    # check of 1.87.1: backups only count when confirmed, one wait in both views, damaged days of the log
    "114b81696796a67fa25abf4b3d5899bbc95ebd1bfb5ca053e2b3620739c0233f": "20270102-pruefung-1",
}

CDN_HOSTS = (
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "cdn.jsdelivr.net",
    "unpkg.com",
    "cdnjs.cloudflare.com",
    "use.typekit.net",
    "fonts.bunny.net",
)


def _bundle() -> str:
    return BUNDLE.read_text(encoding="utf-8")


def _sums() -> dict[str, str]:
    sums: dict[str, str] = {}
    for line in (BRAND / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        if line.strip():
            digest, name = line.split(maxsplit=1)
            sums[name.strip()] = digest
    return sums


def test_tokens_are_scoped_to_the_panel_element() -> None:
    """A .owl-scope block with the brand tokens; no token block left on :root."""
    js = _bundle()
    scoped = re.search(r"\.owl-scope\s*\{[^}]*--acid\s*:\s*#aaff00", js)
    assert scoped, "no .owl-scope token block with --acid in the bundle"
    assert not re.search(r":root\s*\{[^}]*--acid", js), (
        "brand tokens on :root: they match nothing in Home Assistant's shadow root"
    )
    assert ":root{color-scheme" not in js


def test_fonts_come_from_the_integration_and_are_shipped() -> None:
    """Every woff2 the bundle names lies in owl-brand/fonts with its checksum."""
    js = _bundle()
    assert "../owl-brand/fonts/" in js, "font base next to the bundle missing"
    names = set(re.findall(r"([A-Za-z0-9][\w-]*\.woff2)", js))
    assert names, "the bundle names no font file"
    sums = _sums()
    for name in sorted(names):
        path = BRAND / "fonts" / name
        assert path.is_file(), f"{name} is referenced but not shipped"
        entry = sums.get(f"fonts/{name}")
        assert entry, f"{name} has no SHA256SUMS entry"
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry, name


def test_no_font_or_stylesheet_from_another_host() -> None:
    """No CDN host, and no absolute http(s) URL of a font or stylesheet."""
    js = _bundle()
    for host in CDN_HOSTS:
        assert host not in js, host
    remote = re.findall(r"https?://[^\s\"'`)]+?\.(?:woff2?|ttf|otf|eot|css)\b", js)
    assert not remote, remote


def test_panel_version_changes_with_the_bundle() -> None:
    """The sha256 of loader and both bundles is pinned to their _PANEL_VERSION."""
    files = ("topology-panel.js", "topology-bundle.js", "topology-bundle.en.js")
    content = b"".join((BUNDLE.parent / name).read_bytes() for name in files)
    digest = hashlib.sha256(content).hexdigest()
    match = re.search(
        r'^_PANEL_VERSION = "([^"]+)"',
        PANEL_PY.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    assert match, "_PANEL_VERSION not found"
    versions = list(BUNDLE_VERSIONS.values())
    assert len(versions) == len(set(versions)), "a panel version was reused"
    assert digest in BUNDLE_VERSIONS, (
        f"bundle {digest} is not pinned: set a new, never shipped _PANEL_VERSION "
        "and add the pair to BUNDLE_VERSIONS"
    )
    assert BUNDLE_VERSIONS[digest] == match.group(1), (
        f"bundle {digest} shipped as {BUNDLE_VERSIONS[digest]}, "
        f"topology_panel.py says {match.group(1)}"
    )

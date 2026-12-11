"""The real Settings menus of an iPhone (iOS 18/26) and a Samsung Galaxy (One UI 7), as page trees for tech-help films (techhelp.py).

Each page lists its sections and rows in the phone's own order and wording, so a narrated path ("Settings, Privacy & Security, Wired Accessories")
lands on a page that looks like the real one, with the real neighbours around the row being tapped, and a step the narrator skips can be filled in
(Wired Accessories is known to sit inside Privacy & Security). A row's `to` names another page of the same tree. Rows use the uikit_ios row fields:
value, sub, toggle (its default state), check, master (One UI On/Off pill), action. `alias` lists other ways people say the row.
Only menus that tech-help videos visit are here; a row the narrator names that is not in the tree is still drawn (techhelp.py adds it).
"""
from __future__ import annotations

from typing import Any, Dict, List


def _r(label: str, **kw: Any) -> Dict[str, Any]:
    return {"label": label, **kw}


IOS: Dict[str, Dict[str, Any]] = {
    "root": {"title": "Settings", "search": True, "sections": [
        {"rows": [_r("Airplane Mode", toggle=False), _r("Wi-Fi", value="Home", alias=["wifi"]), _r("Bluetooth", value="On"), _r("Cellular", alias=["mobile data"]),
                  _r("Personal Hotspot", value="Off", alias=["hotspot"]), _r("Battery", to="battery")]},
        {"rows": [_r("General", to="general"), _r("Accessibility", to="a11y"), _r("Action Button"), _r("Apple Intelligence & Siri", to="siri", alias=["apple intelligence", "siri"]),
                  _r("Camera", to="camera"), _r("Control Center"), _r("Display & Brightness", alias=["display"]), _r("Home Screen & App Library", alias=["home screen"]),
                  _r("Search", to="search"), _r("StandBy"), _r("Wallpaper")]},
        {"rows": [_r("Notifications", to="notifications"), _r("Sounds & Haptics", alias=["sounds"]), _r("Focus"), _r("Screen Time", to="screentime")]},
        {"rows": [_r("Face ID & Passcode", alias=["face id", "passcode"]), _r("Emergency SOS"), _r("Privacy & Security", to="privacy", alias=["privacy", "privacy and security"])]},
        {"rows": [_r("Game Center"), _r("iCloud", to="icloud"), _r("Wallet & Apple Pay", alias=["wallet"])]},
        {"rows": [_r("Apps", to="apps")]},
    ]},
    "privacy": {"title": "Privacy & Security", "back": "Settings", "sections": [
        {"rows": [_r("Location Services", value="On", to="location", alias=["location"]), _r("Tracking", to="tracking")]},
        {"rows": [_r("Calendars"), _r("Contacts"), _r("Files & Folders"), _r("Focus"), _r("Health"), _r("Local Network"), _r("Microphone", to="microphone"),
                  _r("Photos"), _r("Speech Recognition", to="speechrec"), _r("Camera", to="cameraperm")]},
        {"rows": [_r("Sensitive Content Warning", value="Off"), _r("Safety Check", to="safety")]},
        {"rows": [_r("Analytics & Improvements", to="analytics", alias=["analytics"]), _r("Apple Advertising", to="ads", alias=["personalized ads"])]},
        {"rows": [_r("App Privacy Report", to="privreport", alias=["privacy report"])]},
        {"header": "Security", "rows": [_r("Stolen Device Protection", value="Off"), _r("Wired Accessories", value="Allow When Unlocked", to="wired", alias=["wired accessory"]),
                                        _r("Lockdown Mode", value="Off")]},
    ]},
    "tracking": {"title": "Tracking", "back": "Privacy & Security", "sections": [
        {"footer": "Allow apps to ask to track your activity across other companies' apps and websites.", "rows": [_r("Allow Apps to Request to Track", toggle=True)]}]},
    "ads": {"title": "Apple Advertising", "back": "Privacy & Security", "sections": [
        {"footer": "Turning off Personalized Ads may limit Apple's ability to deliver relevant ads to you.", "rows": [_r("Personalized Ads", toggle=True)]}]},
    "analytics": {"title": "Analytics & Improvements", "back": "Privacy & Security", "sections": [
        {"rows": [_r("Share iPhone Analytics", toggle=True), _r("Share iCloud Analytics", toggle=True)]},
        {"rows": [_r("Improve Siri & Dictation", toggle=True, alias=["improve siri"]), _r("Improve Assistive Voice Features", toggle=True), _r("Improve AR Location Accuracy", toggle=True)]}]},
    "location": {"title": "Location Services", "back": "Privacy & Security", "large": False, "sections": [
        {"rows": [_r("Location Services", toggle=True)]},
        {"rows": [_r("Share My Location")]},
        {"rows": [_r("App Clips"), _r("App Store", value="While Using"), _r("Camera", value="While Using"), _r("Google Maps", value="Always"), _r("Messages", value="Ask"),
                  _r("Safari Websites", value="Never"), _r("Weather", value="While Using"), _r("System Services", to="system")]}]},
    "system": {"title": "System Services", "back": "Location", "large": False, "sections": [
        {"rows": [_r("Cell Network Search", toggle=True), _r("Compass Calibration", toggle=True), _r("Find My iPhone", toggle=True), _r("HomeKit", toggle=True),
                  _r("Location-Based Alerts", toggle=True), _r("Location-Based Suggestions", toggle=True), _r("Setting Time Zone", toggle=True),
                  _r("Significant Locations", value="On", alias=["significant location"])]},
        {"header": "Product Improvement", "rows": [_r("iPhone Analytics", toggle=True), _r("Routing & Traffic", toggle=True), _r("Improve Maps", toggle=True)]}]},
    "microphone": {"title": "Microphone", "back": "Privacy & Security", "large": False, "sections": [
        {"footer": "Applications that have requested access to the microphone will appear here.",
         "rows": [_r("Facebook", toggle=True), _r("Instagram", toggle=True), _r("TikTok", toggle=True), _r("WhatsApp", toggle=True), _r("Zoom", toggle=True)]}]},
    "cameraperm": {"title": "Camera", "back": "Privacy & Security", "large": False, "sections": [
        {"rows": [_r("Facebook", toggle=True), _r("Instagram", toggle=True), _r("TikTok", toggle=True), _r("WhatsApp", toggle=True)]}]},
    # iOS 26 ships "Automatically Allow When Unlocked" (Apple support 111806, checked 2026-12-08)
    "wired": {"title": "Wired Accessories", "back": "Privacy & Security", "large": False, "sections": [
        {"header": "Allow accessories to connect", "rows": [_r("Always Ask", check=False), _r("Ask for New Accessories", check=False),
                                                            _r("Automatically Allow When Unlocked", check=True), _r("Always Allow", check=False)]}]},
    "siri": {"title": "Apple Intelligence & Siri", "back": "Settings", "sections": [
        {"rows": [_r("Apple Intelligence", toggle=True)]},
        {"header": "Siri Requests", "rows": [_r("Talk & Type to Siri", value="Siri or Hey Siri", to="talksiri", alias=["type to siri"]), _r("Siri Responses"), _r("Messaging with Siri"),
                                             _r("Siri & Dictation History", to="sirihistory", alias=["siri history"]), _r("Language", value="English (US)")]},
        {"header": "Suggestions", "rows": [_r("Suggest Apps Before Searching", toggle=True), _r("Show Suggestions in App Library", toggle=True)]}]},
    "sirihistory": {"title": "Siri & Dictation History", "back": "Back", "large": False, "sections": [
        {"rows": [_r("Delete Siri & Dictation History", action="red")]}]},
    "talksiri": {"title": "Talk & Type to Siri", "back": "Apple Intelligence & Siri", "large": False, "sections": [
        {"footer": "Siri listens for “Siri” or “Hey Siri” all the time when this is on.",
         "rows": [_r("Talk to Siri", toggle=True, alias=["hey siri", "listen for siri", "listen for"])]},
        {"rows": [_r("Press Side Button for Siri", toggle=True, alias=["side button"]), _r("Type to Siri", toggle=False)]}]},
    "keyboard": {"title": "Keyboards", "back": "General", "large": False, "sections": [
        {"rows": [_r("Keyboards", value="2"), _r("Text Replacement"), _r("One-Handed Keyboard", value="Off")]},
        {"header": "All Keyboards", "rows": [_r("Auto-Capitalization", toggle=True), _r("Auto-Correction", toggle=True), _r("Smart Punctuation", toggle=True),
                                             _r("Predictive Text", toggle=True), _r("Show Predictions Inline", toggle=True)]},
        {"header": "Dictation", "footer": "Dictation processes many voice inputs on iPhone. Information will be sent to Apple in some cases.",
         "rows": [_r("Enable Dictation", toggle=True, alias=["dictation"]), _r("Auto-Punctuation", toggle=True, alias=["auto punctuation"])]}]},
    "a11y": {"title": "Accessibility", "back": "Settings", "sections": [
        {"header": "Vision", "rows": [_r("VoiceOver", value="Off"), _r("Zoom", value="Off"), _r("Display & Text Size"), _r("Spoken Content")]},
        {"header": "Physical and Motor", "rows": [_r("Touch"), _r("Face ID & Attention"), _r("Switch Control", value="Off"), _r("Voice Control", value="Off", to="voicecontrol"),
                                                  _r("Side Button")]},
        {"header": "Hearing", "rows": [_r("Hearing Devices"), _r("Sound Recognition", value="Off", to="soundrec", alias=["sound and name recognition"]),
                                       _r("Audio & Visual", to="audiovisual", alias=["audio and visual"]), _r("Live Captions")]},
        {"header": "Speech", "rows": [_r("Live Speech", value="Off"), _r("Vocal Shortcuts", value="Off", to="vocal"), _r("Personal Voice")]},
        {"header": "General", "rows": [_r("Guided Access", value="Off"), _r("Siri", to="a11ysiri"), _r("Accessibility Shortcut", value="Off")]}]},
    "voicecontrol": {"title": "Voice Control", "back": "Accessibility", "large": False, "sections": [
        {"footer": "Voice Control allows you to use your voice to control your iPhone.", "rows": [_r("Voice Control", toggle=False)]}]},
    "soundrec": {"title": "Sound Recognition", "back": "Accessibility", "large": False, "sections": [
        {"footer": "Your iPhone will continuously listen for certain sounds and notify you when they are recognized.",
         "rows": [_r("Sound Recognition", toggle=True), _r("Name Recognition", toggle=True)]}]},
    "audiovisual": {"title": "Audio & Visual", "back": "Accessibility", "large": False, "sections": [
        {"rows": [_r("Headphone Accommodations"), _r("Background Sounds", value="Off"), _r("Mono Audio", toggle=False)]},
        {"footer": "Live Listen lets your iPhone act as a remote microphone for your connected devices.", "rows": [_r("Live Listen", toggle=True)]}]},
    "vocal": {"title": "Vocal Shortcuts", "back": "Accessibility", "large": False, "sections": [
        {"footer": "Your iPhone listens for the phrases you set up and runs the action.", "rows": [_r("Vocal Shortcuts", toggle=True)]}]},
    "a11ysiri": {"title": "Siri", "back": "Accessibility", "large": False, "sections": [
        {"rows": [_r("Always Listen for “Siri”", toggle=True, alias=["always listen for siri", "always listen"])]},
        {"rows": [_r("Siri Pause Time", value="Default"), _r("Type to Siri", toggle=False)]}]},
    "speechrec": {"title": "Speech Recognition", "back": "Privacy & Security", "large": False, "sections": [
        {"footer": "Applications that have requested access to speech recognition will appear here.",
         "rows": [_r("Facebook", toggle=True), _r("Instagram", toggle=True), _r("TikTok", toggle=True), _r("WhatsApp", toggle=True)]}]},
    "safety": {"title": "Safety Check", "back": "Privacy & Security", "sections": [
        {"footer": "Immediately reset access across all people and apps, and review your account security.", "rows": [_r("Emergency Reset", action="red")]},
        {"footer": "Customize which people and apps can access your information.", "rows": [_r("Manage Sharing & Access", action="blue")]}]},
    "privreport": {"title": "App Privacy Report", "back": "Privacy & Security", "large": False, "sections": [
        {"footer": "See how often apps use your location, microphone, camera and contacts, and which websites they contact.",
         "rows": [_r("Turn On App Privacy Report", action="blue", alias=["turn on app privacy report"])]}]},
    "general": {"title": "General", "back": "Settings", "sections": [
        {"rows": [_r("About"), _r("Software Update", to="update")]},
        {"rows": [_r("AirDrop"), _r("AirPlay & Continuity")]},
        {"rows": [_r("iPhone Storage", to="storage", alias=["storage"]), _r("Background App Refresh", value="On", to="bgrefresh")]},
        {"rows": [_r("Date & Time"), _r("Keyboard", to="keyboard", alias=["keyboards"]), _r("Fonts"), _r("Language & Region"), _r("Dictionary")]},
        {"rows": [_r("VPN & Device Management", alias=["vpn"])]},
        {"rows": [_r("Transfer or Reset iPhone", alias=["reset"])]}]},
    "update": {"title": "Software Update", "back": "General", "large": False, "sections": [
        {"rows": [_r("Automatic Updates", value="On"), _r("Beta Updates", value="Off")]}]},
    "storage": {"title": "iPhone Storage", "back": "General", "large": False, "sections": [
        {"header": "Recommendations", "rows": [_r("Offload Unused Apps", action="blue")]},
        {"rows": [_r("iOS", value="17.06 GB"), _r("Apple Intelligence", value="7.4 GB"), _r("Photos", value="12.3 GB"), _r("Messages", value="4.1 GB"), _r("System Data", value="9.8 GB")]}]},
    "bgrefresh": {"title": "Background App Refresh", "back": "General", "large": False, "sections": [
        {"rows": [_r("Background App Refresh", value="Wi-Fi & Cellular Data")]},
        {"rows": [_r("Facebook", toggle=True), _r("Instagram", toggle=True), _r("TikTok", toggle=True), _r("YouTube", toggle=True)]}]},
    "battery": {"title": "Battery", "back": "Settings", "sections": [
        {"rows": [_r("Battery Percentage", toggle=False), _r("Low Power Mode", toggle=False)]},
        {"rows": [_r("Battery Health", value="Normal"), _r("Charging", to="charging")]}]},
    "charging": {"title": "Charging", "back": "Battery", "large": False, "sections": [
        {"header": "Charging Optimization", "rows": [_r("Optimized Battery Charging", check=True), _r("80% Limit", check=False), _r("None", check=False)]}]},
    "camera": {"title": "Camera", "back": "Settings", "sections": [
        {"rows": [_r("Formats"), _r("Record Video", value="1080p at 30 fps"), _r("Preserve Settings")]},
        {"header": "Composition", "rows": [_r("Grid", toggle=False), _r("Level", toggle=False), _r("Mirror Front Camera", toggle=False), _r("View Outside the Frame", toggle=True)]},
        {"rows": [_r("Scan QR Codes", toggle=True), _r("Show Detected Text", toggle=True), _r("Prioritize Faster Shooting", toggle=True)]}]},
    "notifications": {"title": "Notifications", "back": "Settings", "sections": [
        {"rows": [_r("Show Previews", value="Always"), _r("Screen Sharing", value="Notifications Off")]},
        {"rows": [_r("Summarize Notifications", value="On", alias=["notification summaries"])]}]},
    "screentime": {"title": "Screen Time", "back": "Settings", "sections": [
        {"rows": [_r("App & Website Activity"), _r("Downtime"), _r("App Limits"), _r("Always Allowed")]},
        {"rows": [_r("Screen Distance"), _r("Communication Safety"), _r("Content & Privacy Restrictions")]}]},
    "icloud": {"title": "iCloud", "back": "Apple Account", "sections": [
        {"header": "Storage", "rows": [_r("Manage Account Storage", alias=["manage storage"])]},
        {"header": "Saved to iCloud", "rows": [_r("Photos", value="On"), _r("iCloud Drive", value="On"), _r("iCloud Backup", value="On", alias=["backup"])]}]},
    "apps": {"title": "Apps", "back": "Settings", "sections": [
        {"rows": [_r("Default Apps"), _r("Hidden Apps")]},
        {"rows": [_r("App Store", to="appstore"), _r("Camera"), _r("Facebook"), _r("Gmail"), _r("Mail"), _r("Messages", to="messages"), _r("Phone", to="phone"),
                  _r("Photos"), _r("Safari", to="safari"), _r("YouTube")]}]},
    "appstore": {"title": "App Store", "back": "Apps", "large": False, "sections": [
        {"header": "Automatic Downloads", "rows": [_r("App Downloads", toggle=True), _r("App Updates", toggle=True)]},
        {"rows": [_r("In-App Ratings & Reviews", toggle=True), _r("Personalized Recommendations", toggle=True), _r("Video Autoplay", value="On")]}]},
    "messages": {"title": "Messages", "back": "Apps", "large": False, "sections": [
        {"rows": [_r("iMessage", toggle=True), _r("Show Contact Photos", toggle=True), _r("Text Message Forwarding"), _r("Send Read Receipts", toggle=True, alias=["read receipts"]),
                  _r("RCS Messaging", toggle=True)]},
        {"header": "Message Filtering", "rows": [_r("Unknown & Spam", to="msgfilter", alias=["filter unknown senders"])]}]},
    "msgfilter": {"title": "Unknown & Spam", "back": "Messages", "large": False, "sections": [
        {"rows": [_r("Screen Unknown Senders", toggle=False, alias=["unknown senders"]), _r("Filter Spam", toggle=False)]}]},
    "phone": {"title": "Phone", "back": "Apps", "large": False, "sections": [
        {"header": "Calls", "rows": [_r("Announce Calls", value="Never"), _r("Live Voicemail", toggle=True), _r("Call Blocking & Identification"), _r("Blocked Contacts")]},
        {"header": "Screen Unknown Callers", "rows": [_r("Never", check=True), _r("Ask Reason for Calling", check=False), _r("Silence", check=False, alias=["silence unknown callers"])]}]},
    # Settings > Search (iOS 18/26): recent + related content, and the switch that sends Safari, Siri and Spotlight searches to Apple
    # (Apple: "Help Apple Improve Search"; iOS 26 screens read "Share My Searches")
    "search": {"title": "Search", "back": "Settings", "sections": [
        {"rows": [_r("Show Recent Searches", toggle=True, alias=["recent searches"]), _r("Show Related Content", toggle=True, alias=["related content"])]},
        {"footer": "Help improve Search by sending Apple the searches you enter into Safari, Siri, and Spotlight.",
         "rows": [_r("Share My Searches", toggle=True, alias=["help apple improve search", "improve search"])]},
        {"header": "Show Content in Search", "rows": [_r("App Store"), _r("Calendar"), _r("Contacts"), _r("Files"), _r("Mail"), _r("Messages"), _r("Notes"), _r("Photos"), _r("Safari")]}]},
    "searchengine": {"title": "Search Engine", "back": "Safari", "large": False, "sections": [
        {"rows": [_r("Google", check=True), _r("Yahoo", check=False), _r("Bing", check=False), _r("DuckDuckGo", check=False, alias=["duck duck go"]), _r("Ecosia", check=False)]}]},
    "safari": {"title": "Safari", "back": "Apps", "large": False, "sections": [
        {"header": "Search", "rows": [_r("Search Engine", value="Google", to="searchengine"), _r("Search Engine Suggestions", toggle=True), _r("Safari Suggestions", toggle=True),
                                      _r("Show Recent Searches", toggle=True), _r("Preload Top Hit", toggle=True)]},
        {"header": "Privacy & Security", "rows": [_r("Prevent Cross-Site Tracking", toggle=True), _r("Hide IP Address", value="From Trackers"),
                                                  _r("Fraudulent Website Warning", toggle=True), _r("Not Secure Connection Warning", toggle=True)]},
        {"rows": [_r("Clear History and Website Data", action="blue", alias=["clear history"])]}]},
}

ONEUI: Dict[str, Dict[str, Any]] = {
    "root": {"title": "Settings", "sections": [
        {"rows": [_r("Connections", sub="Wi-Fi • Bluetooth • SIM manager", to="conn"), _r("Connected devices", sub="Quick Share • Android Auto")]},
        {"rows": [_r("Modes and Routines"), _r("Sounds and vibration", alias=["sounds"]), _r("Notifications", to="notif"), _r("Display"), _r("Battery", to="battery")]},
        {"rows": [_r("Wallpaper and style"), _r("Themes"), _r("Home screen"), _r("Lock screen and AOD", alias=["lock screen"])]},
        {"rows": [_r("Security and privacy", sub="Biometrics • Permission manager", to="sec", alias=["security", "privacy", "security & privacy"]),
                  _r("Location", sub="Location requests", to="loc"), _r("Safety and emergency")]},
        {"rows": [_r("Accounts and backup"), _r("Google", sub="Google services", to="google")]},
        {"rows": [_r("Advanced features", to="adv"), _r("Galaxy AI", to="ai")]},
        {"rows": [_r("Digital Wellbeing and parental controls", alias=["digital wellbeing"]), _r("Device care"), _r("Apps", to="apps"), _r("General management", to="genmgmt"),
                  _r("Accessibility"), _r("Software update"), _r("About phone")]},
    ]},
    "conn": {"title": "Connections", "back": "Settings", "sections": [
        {"rows": [_r("Wi-Fi", toggle=True), _r("Bluetooth", toggle=True), _r("NFC and contactless payments", toggle=True, alias=["nfc"])]},
        {"rows": [_r("Airplane mode", toggle=False)]},
        {"rows": [_r("SIM manager"), _r("Mobile networks"), _r("Data usage"), _r("Mobile Hotspot and Tethering", alias=["hotspot"])]},
        {"rows": [_r("More connection settings")]}]},
    "notif": {"title": "Notifications", "back": "Settings", "sections": [
        {"rows": [_r("App notifications"), _r("Lock screen notifications")]},
        {"rows": [_r("Do not disturb", toggle=False)]},
        {"rows": [_r("Advanced settings")]}]},
    "battery": {"title": "Battery", "back": "Settings", "sections": [
        {"rows": [_r("Power saving", toggle=False)]},
        {"rows": [_r("Background usage limits"), _r("Charging settings", to="charging")]}]},
    "charging": {"title": "Charging settings", "back": "Battery", "sections": [
        {"rows": [_r("Fast charging", toggle=True), _r("Super fast charging", toggle=True)]},
        {"header": "Battery protection", "rows": [_r("Basic", check=True), _r("Adaptive", check=False), _r("Maximum", check=False, alias=["80%"])]}]},
    "sec": {"title": "Security and privacy", "back": "Settings", "sections": [
        {"header": "Security", "rows": [_r("Auto Blocker", value="Off", to="autoblock", alias=["automatic blocker", "auto block"]), _r("Lost device protection"), _r("App security"), _r("Updates")]},
        {"header": "Privacy", "rows": [_r("Permissions used in last 24 hours"), _r("Permission manager", to="permmgr"), _r("Privacy controls", to="privctl"), _r("More privacy settings", to="moreprivacy")]},
        {"rows": [_r("Biometrics"), _r("Samsung Pass"), _r("Secure Folder"), _r("Private Share")]}]},
    "autoblock": {"title": "Auto Blocker", "back": "Security", "sections": [
        {"rows": [_r("Auto Blocker", toggle=False, master=True)]},
        {"footer": "Auto Blocker helps keep you safe from security threats, suspicious activity and privacy risks.",
         "header": "Additional protections", "rows": [_r("App security check", toggle=True), _r("Block commands by USB cable", toggle=True, alias=["usb"]),
                                                     _r("Block images with malware", toggle=True)]}]},
    "moreprivacy": {"title": "More privacy settings", "back": "Privacy", "sections": [
        {"rows": [_r("Android System Intelligence"), _r("Customisation Service", toggle=True, alias=["customization service"]), _r("Send diagnostic data", toggle=True),
                  _r("Usage and diagnostics", toggle=True)]},
        {"rows": [_r("Ads", to="gads"), _r("Autofill service from Google")]}]},
    "loc": {"title": "Location", "back": "Settings", "sections": [
        {"rows": [_r("Location", toggle=True, master=True)]},
        {"rows": [_r("App permissions"), _r("Location services"), _r("Improve accuracy")]}]},
    "google": {"title": "Google services", "back": "Settings", "large": False, "sections": [
        {"rows": [_r("Manage your Google Account")]},
        {"rows": [_r("All services", to="gall")]}]},
    "gall": {"title": "All services", "back": "Google", "large": False, "sections": [
        {"header": "Privacy & security", "rows": [_r("Ads", to="gads"), _r("Usage & diagnostics", toggle=True), _r("Find My Device")]},
        {"header": "Search, Assistant & Voice", "rows": [_r("Voice Match", to="voicematch")]}]},
    "voicematch": {"title": "Voice Match", "back": "All services", "large": False, "sections": [
        {"footer": "Access your assistant hands-free by saying \"Hey Google\".", "rows": [_r("Hey Google", toggle=True, alias=["ok google"])]}]},
    "adv": {"title": "Advanced features", "back": "Settings", "sections": [
        {"rows": [_r("Bixby", to="bixby"), _r("Side button"), _r("Motions and gestures"), _r("Video brightness", value="Normal")]}]},
    "bixby": {"title": "Bixby", "back": "Advanced features", "large": False, "sections": [
        {"rows": [_r("Voice wake-up", toggle=True, alias=["hey bixby", "wake up"]), _r("Bixby key"), _r("Language and voice style")]}]},
    "genmgmt": {"title": "General management", "back": "Settings", "sections": [
        {"rows": [_r("Language"), _r("Samsung Keyboard settings", to="skb", alias=["samsung keyboard", "keyboard settings"]), _r("Keyboard list and default"), _r("Date and time")]}]},
    "skb": {"title": "Samsung Keyboard", "back": "General management", "large": False, "sections": [
        {"header": "Smart typing", "rows": [_r("Predictive text", toggle=True), _r("Suggest text corrections", toggle=True)]},
        {"header": "Voice input", "rows": [_r("Voice input", toggle=True, alias=["voice typing"]), _r("Show voice input key", toggle=True)]}]},
    "privctl": {"title": "Privacy controls", "back": "Security and privacy", "large": False, "sections": [
        {"rows": [_r("Camera access", toggle=True), _r("Microphone access", toggle=True, alias=["mic access"]), _r("Show clipboard access", toggle=True)]}]},
    "permmgr": {"title": "Permission manager", "back": "Security and privacy", "sections": [
        {"rows": [_r("Camera"), _r("Contacts"), _r("Location"), _r("Microphone", to="micperm"), _r("Phone"), _r("Photos and videos")]}]},
    "micperm": {"title": "Microphone", "back": "Permission manager", "large": False, "sections": [
        {"header": "Allowed only while in use", "rows": [_r("Facebook", value="Allowed"), _r("Instagram", value="Allowed"), _r("TikTok", value="Allowed"), _r("WhatsApp", value="Allowed")]}]},
    "gads": {"title": "Ads", "back": "Back", "sections": [
        {"rows": [_r("Delete advertising ID", action="blue", alias=["advertising id"])]},
        {"rows": [_r("Ad privacy")]}]},
    "ai": {"title": "Galaxy AI", "back": "Settings", "sections": [
        {"rows": [_r("Process data only on device", toggle=False, alias=["on device"])]},
        {"rows": [_r("Call assist"), _r("Chat assist"), _r("Writing assist"), _r("Photo assist")]}]},
    "apps": {"title": "Apps", "back": "Settings", "sections": [
        {"rows": [_r("Choose default apps", alias=["default apps"])]},
        {"rows": [_r("Chrome"), _r("Facebook"), _r("Gmail"), _r("Messages"), _r("Phone", to="phone"), _r("Samsung Internet"), _r("YouTube")]}]},
    "phone": {"title": "Call settings", "back": "Phone", "sections": [
        {"rows": [_r("Block numbers"), _r("Caller ID and spam protection", value="Off", to="spam", alias=["spam protection", "caller id"])]},
        {"rows": [_r("Call alerts and ringtone"), _r("Voicemail")]}]},
    "spam": {"title": "Caller ID and spam protection", "back": "Call settings", "sections": [
        {"rows": [_r("Caller ID and spam protection", toggle=False, master=True)]},
        {"rows": [_r("Block spam and scam calls", toggle=False, alias=["block spam calls", "scam calls"])]}]},
}

# A smart TV's own Settings (the menus TV privacy videos walk: the viewing-data / ACR switch each maker names differently, ads, voice).
TV: Dict[str, Dict[str, Any]] = {
    "root": {"title": "Settings", "sections": [
        {"rows": [_r("Picture", alias=["picture settings"]), _r("Sound"), _r("Connection", alias=["network"]), _r("General", to="tvgeneral"),
                  _r("Privacy", to="tvprivacy", alias=["privacy settings", "terms and privacy", "terms & privacy"]), _r("Support"),
                  _r("Accessibility")]}]},
    "tvprivacy": {"title": "Privacy", "back": "Settings", "sections": [
        {"rows": [_r("Viewing Information Services", toggle=True, sub="Shares what you watch with the maker and its partners",
                     alias=["viewing information", "viewing data", "live plus", "acr", "automatic content recognition", "smart interactivity"]),
                  _r("Interest-Based Advertisement", toggle=True, alias=["interest based ads", "ad tracking", "personalized ads", "interest based advertising"]),
                  _r("Voice Recognition Services", toggle=True, alias=["voice recognition", "voice services"]),
                  _r("Limit Ad Tracking", toggle=False, alias=["limit tracking"])]},
        {"header": "Your data", "rows": [_r("Reset Advertising ID", action=True, alias=["advertising id"]), _r("Privacy Notice")]}]},
    "tvgeneral": {"title": "General", "back": "Settings", "sections": [
        {"rows": [_r("Eco Solution", alias=["power saving"]), _r("Auto Power Off", value="4 Hours", alias=["auto off"]),
                  _r("Start Screen Options", alias=["start screen"]), _r("Auto Play Last App", toggle=True, alias=["auto play"]),
                  _r("Software Update", alias=["update"]), _r("Reset")]}]},
}

# Mail + account settings in a web browser (the "turn off AI / data sharing in your email" videos): plain titles, no brand marks.
WEB: Dict[str, Dict[str, Any]] = {
    "root": {"title": "Settings", "sections": [
        {"rows": [_r("General", to="wgeneral", alias=["general tab"]), _r("Labels"), _r("Inbox"), _r("Accounts"),
                  _r("Filters and Blocked Addresses", alias=["filters", "blocked addresses"]), _r("Forwarding and POP/IMAP", alias=["forwarding"]),
                  _r("Data & Privacy", to="wdata", alias=["data and privacy", "manage your account"]), _r("Security", to="wsecurity")]}]},
    "wgeneral": {"title": "General", "back": "Settings", "sections": [
        {"header": "Smart features", "rows": [
            _r("Smart features", toggle=True, sub="Let your email, chat and meetings be used to give you smart features",
               alias=["smart features and personalization", "ai features", "smart features and personalisation"]),
            _r("Smart features in other products", toggle=True, sub="Use your data across other apps and services", alias=["other products"])]},
        {"header": "Writing", "rows": [_r("Smart Compose", toggle=True, alias=["writing suggestions"]), _r("Smart Reply", toggle=True),
                                      _r("Undo Send", value="5 seconds", alias=["undo"])]},
        {"header": "Images", "rows": [_r("Always display external images", check=True, alias=["display external images"]),
                                     _r("Ask before displaying external images", check=False, alias=["ask before displaying"])]},
        {"rows": [_r("Save Changes", action=True, alias=["save"])]}]},
    "wdata": {"title": "Data & Privacy", "back": "Settings", "sections": [
        {"header": "History settings", "rows": [_r("Web & App Activity", toggle=True, alias=["web and app activity"]),
                                                _r("Location History", toggle=True, alias=["timeline"]),
                                                _r("Video History", toggle=True, alias=["watch history", "youtube history"])]},
        {"header": "Ads", "rows": [_r("Personalized ads", toggle=True, alias=["ad personalization", "my ad center", "personalised ads"])]},
        {"rows": [_r("Download your data", action=True, alias=["download data"]), _r("Delete a service or your account", action=True)]}]},
    "wsecurity": {"title": "Security", "back": "Settings", "sections": [
        {"rows": [_r("2-Step Verification", toggle=False, alias=["two step verification", "2 step verification", "two factor", "2fa"]),
                  _r("Passkeys", alias=["passkey"]), _r("Recovery phone"), _r("Recovery email")]},
        {"header": "Your devices", "rows": [_r("Manage all devices", action=True, alias=["your devices"]), _r("Recent security activity")]}]},
}

TREES: Dict[str, Dict[str, Dict[str, Any]]] = {"ios": IOS, "oneui": ONEUI}
TREES.update(tv=TV, web=WEB)


def parents(tree: Dict[str, Dict[str, Any]]) -> Dict[str, str]:
    """page key -> the page key that opens it (first link found from the root, breadth first)."""
    out: Dict[str, str] = {}
    queue: List[str] = ["root"]
    while queue:
        k = queue.pop(0)
        for sec in tree[k]["sections"]:
            for row in sec["rows"]:
                to = row.get("to")
                if to and to in tree and to != "root" and to not in out and to != k:
                    out[to] = k
                    queue.append(to)
    return out

/* Chhobighor guest page language: English, Bengali (বাংলা) and Hindi (हिन्दी).
 *
 * Loaded by the guest pages (send, welcome, gallery) before their own script.
 * The couple picks the default in Settings (config "guest_language", sent by
 * /api/info); a guest can switch on their own phone, which is remembered in
 * localStorage "chg-lang" and wins over the default.
 *
 * Static text: an element with data-i18n="key" keeps its English in the HTML;
 * the other languages replace its innerHTML (data-i18n-ph does the same for a
 * placeholder, data-i18n-aria for an aria-label). Text a page builds in script
 * comes from I18N.t(key, {vars}), with English in S.en below. Strings here are
 * ours, never a guest's, so they may hold simple markup; values passed in vars
 * are escaped by I18N.html().
 *
 * The printed table cards (/print, on the laptop) use the card_* strings
 * through I18N.tIn(lang, key), since a card can show two languages at once.
 *
 * Translations: please have a native speaker check them before the wedding.
 */
(function () {
  "use strict";
  var LANGS = [["en", "English"], ["bn", "বাংলা"], ["hi", "हिन्दी"]];
  var LOCALE = { en: undefined, bn: "bn-IN", hi: "hi-IN" };
  var STORE_KEY = "chg-lang";

  var S = {
    en: {
      send_title: "Send photos",
      wv_note: "This window may not be able to open your photos. If the button below does nothing, open <b>Chrome</b> and go to <b>{addr}</b>, or scan code 2 on the TV.",
      tip_stuck: "<strong>Stuck or stopped?</strong> Your phone may have switched to mobile data. Rejoin {ssid}, reopen this page and tap Try again. Finished photos are not sent twice.",
      wedding_wifi: "the wedding Wi-Fi",
      consent_needed: "Please tick the box to say it’s okay to show these.",
      thumb_video: "VIDEO",
      thumb_file: "FILE",
      thumb_photo: "PHOTO",
      f_empty: "Empty, skipped",
      f_big: "Too big",
      f_retry: "Reconnecting…",
      f_sent: "Sent",
      f_not_sent: "Not sent",
      sending: "Sending…",
      sending_hint: "Keep this page open. It only takes a few seconds.",
      sent_title: "Sent!",
      sent_count_one: "1 item reached the laptop.",
      sent_count_other: "{n} items reached the laptop.",
      thanks: "Thank you! The couple’s team will check these, then they’ll appear on the big screen.",
      thanks_named: "Thank you, {name}! The couple’s team will check these, then they’ll appear on the big screen.",
      not_sent: "{n} not sent: {reason}.",
      not_sent_reason: "too big or not a photo/video",
      paused: "Paused",
      refused: "The laptop refused this file.",
      lost: "Lost the connection to the laptop. Check you’re still on the wedding Wi-Fi, then tap Try again. Nothing already sent will be sent twice.",
      welcome: "Welcome!",
      welcome_title: "Welcome",
      gallery_title: "Gallery",
      gallery_default: "Wedding gallery",
      gallery_of: "{couple}’s gallery",
      g_off_sub: "Photos the couple shares will appear here.",
      g_off_title: "The gallery isn’t open yet",
      g_off_text: "The couple will open it during or after the celebrations. Keep this page and check back later.",
      g_unreachable_title: "Can’t reach the gallery",
      g_unreachable_text: "Check you’re still on the wedding Wi-Fi, then reload this page.",
      g_all: "All",
      g_other: "Other",
      g_count_one: "1 photo or video shared by the couple",
      g_count_other: "{n} photos and videos shared by the couple",
      g_save_all: "Save all {n} photos ({size})",
      g_ios_zip: "Opens in Files. Or save photos one by one.",
      g_tap: "Tap a photo to see it full size and save it.",
      g_photo_by: "Photo by {who}",
      g_video_by: "Video by {who}",
      g_a_guest: "a guest",
      g_empty_title: "Nothing here yet",
      g_empty_text: "The couple hasn’t shared photos from this part yet.",
      p_title: "Photos of {name}",
      p_gone_title: "This link doesn’t work any more",
      p_gone_text: "The couple has stopped sharing these photos. Ask them for a new link.",
      g_cant_show: "This photo can’t be shown in this browser, but you can still save it.",
      g_save_video: "Save video",
      g_save_video_size: "Save video ({size})",
      g_save_photo: "Save to phone",
      g_ios_tip: "Tip: press and hold the photo, then tap Save to Photos.",
      g_like: "Love this photo",
      g_unlike: "You love this photo. Tap to take it back",
      g_like_busy: "That was quick! Try again in a minute.",
      // printed table cards (/print)
      card_kicker: "Share your photos with us",
      card_title: "Put your photos on the big screen",
      card_join: "Join the Wi-Fi",
      card_join_sub: "Scan with your phone’s camera",
      card_wifi: "Wi-Fi: {name}",
      card_pass: "Password: {pass}",
      card_nopass: "No password",
      card_open: "Open the page",
      card_open_sub: "Scan, or type in any browser",
      card_send: "Send",
      card_send_text: "Pick your photos and videos. They go at full quality and appear on the big screen once the couple’s team has checked them.",
      card_tip: "Phone says “no internet”? That’s fine: stay connected.",
      card_noapp: "No app · no internet needed",
      // "My photos" (/mine)
      mine_title: "My photos",
      find_title: "Find photos you’re in",  // the /find tab title
      mine_wall_one: "1 on the big screen",
      mine_wall_other: "{n} on the big screen",
      mine_waiting_one: "1 waiting for the couple",
      mine_waiting_other: "{n} waiting for the couple",
      mine_hidden_one: "1 not shown",
      mine_hidden_other: "{n} not shown",
      st_wall: "On the big screen",
      st_waiting: "Waiting",
      st_hidden: "Not shown",
      // "Find me" (/find)
      find_found_one: "You’re in 1 photo. Tap it to see it and save it.",
      find_found_other: "You’re in {n} photos. Tap one to see it and save it.",
      find_none: "No photos with you yet. New photos are checked as they come in, so look again later.",
      find_forgot: "Done: your face isn’t kept any more.",
      find_error: "That didn’t work. Check you’re on the wedding Wi‑Fi and try again.",
      find_tile: "Photo with you",
      find_off: "The couple hasn’t switched Find me on.",
      find_angle_front: "Straight",
      find_angle_left: "Left",
      find_angle_right: "Right",
      find_pose_front: "Look straight at the camera",
      find_pose_left: "Turn your head a little to your left",
      find_pose_right: "Turn your head a little to your right",
      find_q_small: "This picture is very small. Take it with the phone’s camera.",
      find_q_dark: "It’s quite dark. Face a window or a light and take it again.",
      find_q_blur: "It looks a little blurry. Hold the phone still and take it again.",
      find_sending_left_one: "Sending your selfie…",
      find_sending_left_other: "Sending your selfies: {n} to go…",
      find_retrying: "Lots of selfies right now. Trying again in {s} s…",
      find_offline: "Can’t reach the couple’s laptop. Trying again…",
      find_queue_one: "In the queue: 1 selfie ahead of yours.",
      find_queue_other: "In the queue: {n} selfies ahead of yours.",
      find_reading: "The laptop is reading your selfies…",
      find_retry: "Your selfies couldn’t be used yet. See below, and retake the ones marked.",
      find_v_ok: "✓ Good",
      find_v_waiting: "Being read…",
      find_v_noface: "No face found",
      find_v_small: "Face too small: hold the phone closer",
      find_v_many: "Someone else is in it: just you, please",
      find_v_mismatch: "Doesn’t look like your other selfies",
      find_retake: "Retake",
      find_add: "Add",
      g_profile: "Your profile",
      g_help: "Help",
      g_close: "Close",
      g_tabs: "Pages",
      tab_send: "Send",
      tab_mine: "My photos",
      tab_find: "Find me",
      tab_gallery: "Gallery",
      p_name: "Your name",
      p_name_ph: "e.g. Riya",
      p_name_hint: "Sent with every photo, so the couple knows who took it. Saved on this phone.",
      p_lang: "Language",
      p_find_none: "Not set up yet",
      p_find_ready_one: "1 selfie saved",
      p_find_ready_other: "{n} selfies saved",
      p_find_wait: "Your selfies are being read…",
      p_find_retry: "A selfie needs retaking",
      p_find_setup: "Set up",
      p_find_update: "Update",
      p_forget: "Forget my face",
      p_forgot: "Done: your face isn’t kept any more.",
      p_tour: "Show the welcome tour again",
      p_private: "Your name and language stay on this phone. Find me keeps a code of your face on the couple’s laptop, never online.",
      onb_for: "Shared with you by",
      onb_hello_lead: "Send your wedding photos to the big screen, and find the ones you’re in.",
      onb_lang: "Choose your language",
      onb_name_title: "What’s your name?",
      onb_name_lead: "It goes with your photos, so the couple knows who took them. Saved on this phone: you won’t type it again.",
      onb_how_title: "How it works",
      onb_how_send: "Pick photos and videos. They go at full quality.",
      onb_how_check: "The couple’s team checks them, then they appear on the big screen.",
      onb_how_mine: "See where yours are in My photos.",
      onb_how_wifi: "No internet needed. Stay on the wedding Wi‑Fi, even if your phone says “no internet”.",
      onb_find_title: "Find photos you’re in",
      onb_find_lead: "Take three quick selfies and the couple’s laptop finds you in the wedding photos. Now, or any time from your profile.",
      onb_find_now: "Set it up now",
      onb_later: "Later",
      onb_start: "Start sending",
      onb_next: "Next",
      onb_back: "Back",
      onb_skip: "Skip",
      sending_as: "Sending as <b>{name}</b>"
    },

    bn: {
      // send page: static
      connected: "সংযুক্ত · ইন্টারনেট লাগবে না",
      who: "কে পাঠাচ্ছেন?",
      who_lead: "যাতে বর-কনে জানতে পারেন ছবিটা কে তুলেছেন।",
      your_name: "আপনার নাম",
      name_ph: "যেমন: রিয়া",
      which_event: "কোন অনুষ্ঠান? (না দিলেও চলবে)",
      note_label: "বর-কনের জন্য দু-কথা (না দিলেও চলবে)",
      note_ph: "যেমন: গায়ে হলুদের লড়াইয়ে কেউ জেতেনি",
      next: "এগিয়ে যান",
      pick_title: "ছবি বেছে নিন",
      pick_lead: "ছবি আর ভিডিও, একবারে 50টা পর্যন্ত। পুরো কোয়ালিটিতে যাবে।",
      pick_btn: "ছবি ও ভিডিও বাছুন",
      pick_sub: "ফোনের গ্যালারি খুলবে · যে কোনো ফোনে চলে",
      consent: "টিভিতে দেখানো, বর-কনের অ্যালবামে রাখা আর বিয়ের গ্যালারিতে অতিথিদের সঙ্গে শেয়ার করায় আমার আপত্তি নেই",
      back: "পিছনে",
      send_more: "আরও পাঠান",
      see_gallery: "বিয়ের গ্যালারি দেখুন",
      try_again: "আবার চেষ্টা করুন",
      tip_no_internet: "<strong>ফোন বলছে “ইন্টারনেট নেই”?</strong> এখানে সেটাই স্বাভাবিক। Android: <em>Keep Wi-Fi connection</em> চাপুন। iPhone: <em>Use without internet</em> চাপুন।",
      tip_still: "<strong>তবুও হচ্ছে না?</strong> বর-কনের বাড়ির কাউকে বলুন। ওঁরা নিজের ফোন থেকে পাঠিয়ে দিতে পারবেন।",
      // send page: from script
      send_title: "ছবি পাঠান",
      wv_note: "এই জানালা থেকে হয়তো ছবি খোলা যাবে না। নিচের বোতাম চাপলে কিছু না হলে <b>Chrome</b> খুলে <b>{addr}</b> ঠিকানায় যান, বা টিভির 2 নম্বর কোডটা স্ক্যান করুন।",
      tip_stuck: "<strong>আটকে গেছে বা থেমে গেছে?</strong> ফোন হয়তো মোবাইল ডেটায় চলে গেছে। আবার {ssid}-এ যুক্ত হন, এই পেজটা খুলে “আবার চেষ্টা করুন” চাপুন। যে ছবি চলে গেছে তা দু’বার যাবে না।",
      wedding_wifi: "বিয়ের Wi-Fi",
      consent_needed: "এগুলো দেখানো যাবে বোঝাতে বাক্সে টিক দিন।",
      thumb_video: "ভিডিও",
      thumb_file: "ফাইল",
      thumb_photo: "ছবি",
      f_empty: "খালি, বাদ দেওয়া হল",
      f_big: "খুব বড়",
      f_retry: "আবার যুক্ত হচ্ছে…",
      f_sent: "পাঠানো হয়েছে",
      f_not_sent: "পাঠানো যায়নি",
      sending: "পাঠানো হচ্ছে…",
      sending_hint: "পেজটা খোলা রাখুন। কয়েক সেকেন্ড লাগবে।",
      sent_title: "পাঠানো হয়ে গেছে!",
      sent_count_one: "1টি ল্যাপটপে পৌঁছে গেছে।",
      sent_count_other: "{n}টি ল্যাপটপে পৌঁছে গেছে।",
      thanks: "ধন্যবাদ! বর-কনের লোকজন দেখে নেওয়ার পর এগুলো বড় পর্দায় আসবে।",
      thanks_named: "ধন্যবাদ, {name}! বর-কনের লোকজন দেখে নেওয়ার পর এগুলো বড় পর্দায় আসবে।",
      not_sent: "{n}টি যায়নি: {reason}।",
      not_sent_reason: "খুব বড়, বা ছবি/ভিডিও নয়",
      paused: "থেমে আছে",
      refused: "ল্যাপটপ এই ফাইলটা নেয়নি।",
      lost: "ল্যাপটপের সঙ্গে যোগাযোগ কেটে গেছে। দেখুন এখনও বিয়ের Wi-Fi-তে আছেন কিনা, তারপর “আবার চেষ্টা করুন” চাপুন। যা চলে গেছে তা আবার যাবে না।",
      // welcome page
      welcome: "স্বাগতম!",
      welcome_title: "স্বাগতম",
      welcome_lead: "আপনি বিয়ের Wi-Fi-তে আছেন। এখানে ইন্টারনেট নেই: এটা শুধু ছবি শেয়ার করার জন্য।",
      send_yours: "আপনার ছবি পাঠান",
      wv_steps: "<b>এই ছোট জানালা থেকে ছবি খোলা যাবে না।</b><ol><li>নিচের <b>এগিয়ে যান</b> চাপুন।</li><li><b>Chrome</b> খুলে নিচের ঠিকানায় যান, বা টিভির 2 নম্বর কোডটা স্ক্যান করুন।</li></ol>",
      continue: "এগিয়ে যান",
      wv_done: "সব ঠিক আছে। এই জানালা নিজেই বন্ধ হয়ে যাবে; তারপর Chrome খুলুন।",
      addr_lead: "বিয়ের পেজের ঠিকানা",
      addr_any: "এই Wi-Fi-তে যে কোনো ব্রাউজারে খুলবে",
      welcome_tip: "এখানে ছবি বাছতে গিয়ে গ্যালারি না খুললে, এই জানালা বন্ধ করে উপরের ঠিকানাটা ব্রাউজারে খুলুন।",
      // gallery page
      send_photos: "ছবি পাঠান",
      loading: "লোড হচ্ছে…",
      choose_event: "অনুষ্ঠান বাছুন",
      back_to_gallery: "গ্যালারিতে ফিরুন",
      previous: "আগেরটা",
      next_item: "পরেরটা",
      gallery_title: "গ্যালারি",
      gallery_default: "বিয়ের গ্যালারি",
      gallery_of: "{couple} · গ্যালারি",
      g_off_sub: "বর-কনে যে ছবি শেয়ার করবেন, সেগুলো এখানে দেখা যাবে।",
      g_off_title: "গ্যালারি এখনও খোলেনি",
      g_off_text: "অনুষ্ঠানের মধ্যে বা পরে বর-কনে এটা খুলে দেবেন। পেজটা রেখে দিন, পরে আবার দেখুন।",
      g_unreachable_title: "গ্যালারিতে পৌঁছনো যাচ্ছে না",
      g_unreachable_text: "দেখুন এখনও বিয়ের Wi-Fi-তে আছেন কিনা, তারপর পেজটা আবার লোড করুন।",
      g_all: "সব",
      g_other: "অন্যান্য",
      g_count_one: "বর-কনের শেয়ার করা 1টি ছবি বা ভিডিও",
      g_count_other: "বর-কনের শেয়ার করা {n}টি ছবি ও ভিডিও",
      g_save_all: "সব {n}টি ছবি সেভ করুন ({size})",
      g_ios_zip: "Files অ্যাপে খুলবে। নয়তো একটা একটা করে সেভ করুন।",
      g_tap: "ছবিতে ছুঁয়ে বড় করে দেখুন আর সেভ করুন।",
      g_photo_by: "ছবি: {who}",
      g_video_by: "ভিডিও: {who}",
      g_a_guest: "একজন অতিথি",
      g_empty_title: "এখানে এখনও কিছু নেই",
      g_empty_text: "এই অংশের ছবি বর-কনে এখনও শেয়ার করেননি।",
      p_title: "{name}-এর ছবি",
      p_gone_title: "এই লিংকটা আর কাজ করছে না",
      p_gone_text: "বর-কনে এই ছবিগুলো শেয়ার করা বন্ধ করেছেন। নতুন লিংকের জন্য ওঁদের বলুন।",
      g_cant_show: "এই ব্রাউজারে ছবিটা দেখানো যাচ্ছে না, তবে সেভ করতে পারবেন।",
      g_save_video: "ভিডিও সেভ করুন",
      g_save_video_size: "ভিডিও সেভ করুন ({size})",
      g_save_photo: "ফোনে সেভ করুন",
      g_ios_tip: "টিপ: ছবিটা চেপে ধরে রাখুন, তারপর Save to Photos চাপুন।",
      g_like: "ছবিটা ভালো লেগেছে",
      g_unlike: "আপনার ভালো লেগেছে। ফেরাতে আবার চাপুন",
      g_like_busy: "একটু ধীরে! এক মিনিট পরে আবার চেষ্টা করুন।",
      // printed table cards (/print)
      card_kicker: "আপনার তোলা ছবি আমাদের সঙ্গে শেয়ার করুন",
      card_title: "আপনার ছবি বড় পর্দায় দেখান",
      card_join: "Wi-Fi-তে যুক্ত হন",
      card_join_sub: "ফোনের ক্যামেরা দিয়ে স্ক্যান করুন",
      card_wifi: "Wi-Fi: {name}",
      card_pass: "পাসওয়ার্ড: {pass}",
      card_nopass: "পাসওয়ার্ড লাগবে না",
      card_open: "পেজটা খুলুন",
      card_open_sub: "স্ক্যান করুন, বা যে কোনো ব্রাউজারে লিখুন",
      card_send: "পাঠান",
      card_send_text: "আপনার ছবি আর ভিডিও বেছে নিন। পুরো কোয়ালিটিতে চলে যাবে, আর বর-কনের লোকজন দেখে নেওয়ার পর বড় পর্দায় আসবে।",
      card_tip: "ফোন বলছে “ইন্টারনেট নেই”? কোনো অসুবিধা নেই: যুক্ত থাকুন।",
      card_noapp: "কোনো অ্যাপ লাগবে না · ইন্টারনেট লাগবে না",
      // "My photos" (/mine)
      mine_title: "আমার ছবি",
      mine_lead: "এই ফোন থেকে যা পাঠিয়েছেন, আর সেগুলো বড় পর্দায় উঠেছে কিনা।",
      mine_wall_one: "1টি বড় পর্দায়",
      mine_wall_other: "{n}টি বড় পর্দায়",
      mine_waiting_one: "1টি বর-কনের দেখার অপেক্ষায়",
      mine_waiting_other: "{n}টি বর-কনের দেখার অপেক্ষায়",
      mine_hidden_one: "1টি দেখানো হচ্ছে না",
      mine_hidden_other: "{n}টি দেখানো হচ্ছে না",
      st_wall: "বড় পর্দায়",
      st_waiting: "অপেক্ষায়",
      st_hidden: "দেখানো হচ্ছে না",
      mine_hidden_note: "বর-কনে সব ছবিই রেখে দিচ্ছেন, তবে সবগুলো পর্দায় যায় না।",
      mine_empty_title: "এই ফোন থেকে এখনও কিছু আসেনি",
      mine_empty_text: "এই ফোন থেকে পাঠানো ছবি এখানে দেখা যাবে, সঙ্গে সেগুলো বড় পর্দায় উঠল কিনা।",
      mine_private: "এই তালিকা শুধু এই ফোনেই দেখা যায়।",
      see_mine: "আপনার কোন ছবি পর্দায় উঠল দেখুন",
      find_title: "আপনি যে ছবিগুলোতে আছেন, খুঁজে নিন",
      find_take: "সেলফি তুলুন",
      find_forget: "আমার মুখ ভুলে যান",
      find_save: "ফোনে রাখুন",
      find_notme: "এটা আমি নই",
      find_close: "বন্ধ করুন",
      find_found_one: "আপনি 1টি ছবিতে আছেন। দেখতে আর ফোনে রাখতে ছবিটায় চাপুন।",
      find_found_other: "আপনি {n}টি ছবিতে আছেন। দেখতে আর ফোনে রাখতে যেকোনো ছবিতে চাপুন।",
      find_none: "এখনও আপনার কোনো ছবি পাওয়া যায়নি। নতুন ছবি এলে সেগুলোও দেখা হয়, তাই পরে আবার দেখুন।",
      find_forgot: "হয়ে গেছে: আপনার মুখ আর রাখা হচ্ছে না।",
      find_error: "হল না। বিয়ের ওয়াই-ফাইতে আছেন কিনা দেখে আবার চেষ্টা করুন।",
      find_tile: "আপনার ছবি",
      find_off: "বর-কনে ‘আমাকে খুঁজুন’ এখনও চালু করেননি।",
      find_lead3: "তিনটে ছোট্ট সেলফি তুলুন (সোজা, তারপর দুই পাশে একটু ঘুরে), বর-কনের ল্যাপটপ বিয়ের যে ছবিগুলোতে আপনি আছেন সেগুলো খুঁজে দেবে।",
      find_consent2: "আমি রাজি: আমার সেলফিগুলো বর-কনের ল্যাপটপে দেখা হবে এবং সঙ্গে সঙ্গে মুছে ফেলা হবে। শুধু আমার মুখের একটা সংকেত ওই ল্যাপটপে থাকবে, যতক্ষণ না আমি “আমার মুখ ভুলে যান” চাপি বা বিয়ের পরে বর-কনে সেটা মুছে দেন। ইন্টারনেটে কিছুই যায় না।",
      find_start: "শুরু করুন",
      find_tip_light: "জানালা বা আলোর দিকে মুখ করুন, উল্টো দিকে নয়",
      find_tip_alone: "ছবিতে শুধু আপনি",
      find_tip_close: "ফোন হাত লম্বা করে, চোখের সমান উচ্চতায় ধরুন",
      find_tip_clear: "সানগ্লাস বা মাস্ক ছাড়া",
      find_again: "আবার তুলুন",
      find_use: "তবুও এটাই নিন",
      find_skip: "এটা বাদ দিন",
      find_more: "আরও দেখুন",
      find_retake_all: "তিনটেই আবার তুলুন",
      find_angle_front: "সোজা",
      find_angle_left: "বাঁ দিক",
      find_angle_right: "ডান দিক",
      find_pose_front: "সোজা ক্যামেরার দিকে তাকান",
      find_pose_left: "মাথা একটু বাঁ দিকে ঘোরান",
      find_pose_right: "মাথা একটু ডান দিকে ঘোরান",
      find_q_small: "ছবিটা খুব ছোট। ফোনের ক্যামেরা দিয়ে তুলুন।",
      find_q_dark: "বেশ অন্ধকার। জানালা বা আলোর দিকে মুখ করে আবার তুলুন।",
      find_q_blur: "একটু ঝাপসা লাগছে। ফোন স্থির রেখে আবার তুলুন।",
      find_sending_left_one: "আপনার সেলফি পাঠানো হচ্ছে…",
      find_sending_left_other: "আপনার সেলফিগুলো পাঠানো হচ্ছে: আর {n}টি বাকি…",
      find_retrying: "এখন অনেক সেলফি আসছে। {s} সেকেন্ড পরে আবার চেষ্টা করা হবে…",
      find_offline: "বর-কনের ল্যাপটপের সাথে যোগাযোগ হচ্ছে না। আবার চেষ্টা করা হচ্ছে…",
      find_queue_one: "লাইনে আছে: আপনার আগে 1টি সেলফি।",
      find_queue_other: "লাইনে আছে: আপনার আগে {n}টি সেলফি।",
      find_reading: "ল্যাপটপ আপনার সেলফিগুলো দেখছে…",
      find_retry: "আপনার সেলফিগুলো এখনও কাজে লাগানো যায়নি। নিচে দেখুন, আর চিহ্ন দেওয়াগুলো আবার তুলুন।",
      find_v_ok: "✓ ঠিক আছে",
      find_v_waiting: "দেখা হচ্ছে…",
      find_v_noface: "মুখ পাওয়া যায়নি",
      find_v_small: "মুখ খুব ছোট: ফোন আরেকটু কাছে ধরুন",
      find_v_many: "আরও কেউ আছেন: শুধু আপনি, প্লিজ",
      find_v_mismatch: "আপনার অন্য সেলফিগুলোর মতো লাগছে না",
      find_retake: "আবার তুলুন",
      find_add: "যোগ করুন",
      change: "বদলান",
      g_profile: "আপনার প্রোফাইল",
      g_help: "সাহায্য",
      g_close: "বন্ধ করুন",
      g_tabs: "পাতা",
      tab_send: "পাঠান",
      tab_mine: "আমার ছবি",
      tab_find: "আমাকে খুঁজুন",
      tab_gallery: "গ্যালারি",
      p_name: "আপনার নাম",
      p_name_ph: "যেমন রিয়া",
      p_name_hint: "প্রতিটি ছবির সঙ্গে যায়, যাতে বর-কনে জানেন কে তুলেছেন। এই ফোনেই রাখা থাকে।",
      p_lang: "ভাষা",
      p_find_none: "এখনও চালু করা হয়নি",
      p_find_ready_one: "1টি সেলফি রাখা আছে",
      p_find_ready_other: "{n}টি সেলফি রাখা আছে",
      p_find_wait: "আপনার সেলফিগুলো দেখা হচ্ছে…",
      p_find_retry: "একটা সেলফি আবার তুলতে হবে",
      p_find_setup: "চালু করুন",
      p_find_update: "বদলান",
      p_forget: "আমার মুখ ভুলে যান",
      p_forgot: "হয়ে গেছে: আপনার মুখ আর রাখা হচ্ছে না।",
      p_tour: "স্বাগত পরিচিতি আবার দেখুন",
      p_private: "আপনার নাম আর ভাষা এই ফোনেই থাকে। ‘আমাকে খুঁজুন’ আপনার মুখের একটা সংকেত বর-কনের ল্যাপটপে রাখে, কখনও অনলাইনে নয়।",
      onb_for: "আপনাকে আমন্ত্রণ জানাচ্ছেন",
      onb_hello_lead: "বিয়ের ছবি বড় পর্দায় পাঠান, আর যে ছবিগুলোতে আপনি আছেন সেগুলো খুঁজে নিন।",
      onb_lang: "আপনার ভাষা বেছে নিন",
      onb_name_title: "আপনার নাম কী?",
      onb_name_lead: "এটা আপনার ছবির সঙ্গে যায়, যাতে বর-কনে জানেন কে তুলেছেন। এই ফোনে রাখা থাকবে: আর লিখতে হবে না।",
      onb_how_title: "কীভাবে কাজ করে",
      onb_how_send: "ছবি আর ভিডিও বেছে নিন। সেগুলো পুরো মানে যায়।",
      onb_how_check: "বর-কনের লোকজন দেখে নেন, তারপর সেগুলো বড় পর্দায় ওঠে।",
      onb_how_mine: "আপনারগুলো কোথায় আছে, ‘আমার ছবি’-তে দেখুন।",
      onb_how_wifi: "ইন্টারনেট লাগে না। ফোন “ইন্টারনেট নেই” বললেও বিয়ের ওয়াই-ফাইতেই থাকুন।",
      onb_find_title: "আপনি যে ছবিগুলোতে আছেন, খুঁজে নিন",
      onb_find_lead: "তিনটে ছোট্ট সেলফি তুলুন, বর-কনের ল্যাপটপ বিয়ের ছবিতে আপনাকে খুঁজে দেবে। এখনই, বা পরে যেকোনো সময় প্রোফাইল থেকে।",
      onb_find_now: "এখনই চালু করুন",
      onb_later: "পরে",
      onb_start: "পাঠানো শুরু করুন",
      onb_next: "পরের",
      onb_back: "পিছনে",
      onb_skip: "বাদ দিন",
      sending_as: "<b>{name}</b> হিসেবে পাঠাচ্ছেন"
    },

    hi: {
      // send page: static
      connected: "जुड़ गए · इंटरनेट की ज़रूरत नहीं",
      who: "कौन भेज रहा है?",
      who_lead: "ताकि दूल्हा-दुल्हन जान सकें कि फ़ोटो किसने ली।",
      your_name: "आपका नाम",
      name_ph: "जैसे: रिया",
      which_event: "कौन-सा कार्यक्रम? (चाहें तो)",
      note_label: "दूल्हा-दुल्हन के लिए दो शब्द (चाहें तो)",
      note_ph: "जैसे: हल्दी की लड़ाई, जिसमें कोई नहीं जीता",
      next: "आगे",
      pick_title: "अपनी फ़ोटो चुनें",
      pick_lead: "फ़ोटो और वीडियो, एक बार में 50 तक। पूरी क्वालिटी में भेजे जाएँगे।",
      pick_btn: "फ़ोटो और वीडियो चुनें",
      pick_sub: "आपकी गैलरी खुलेगी · हर फ़ोन पर चलता है",
      consent: "टीवी पर दिखाने, दूल्हा-दुल्हन के एल्बम में रखने और शादी की गैलरी में मेहमानों के साथ शेयर करने की अनुमति है",
      back: "वापस",
      send_more: "और भेजें",
      see_gallery: "शादी की गैलरी देखें",
      try_again: "फिर से कोशिश करें",
      tip_no_internet: "<strong>फ़ोन “इंटरनेट नहीं” दिखा रहा है?</strong> यहाँ यह सामान्य है। Android: <em>Keep Wi-Fi connection</em> दबाएँ। iPhone: <em>Use without internet</em> दबाएँ।",
      tip_still: "<strong>फिर भी नहीं हो रहा?</strong> दूल्हा-दुल्हन के परिवार में किसी से कहें। वे अपने फ़ोन से भेज सकते हैं।",
      // send page: from script
      send_title: "फ़ोटो भेजें",
      wv_note: "हो सकता है यह विंडो आपकी फ़ोटो न खोल पाए। अगर नीचे का बटन कुछ न करे, तो <b>Chrome</b> खोलें और <b>{addr}</b> पर जाएँ, या टीवी पर कोड 2 स्कैन करें।",
      tip_stuck: "<strong>अटक गया या रुक गया?</strong> हो सकता है फ़ोन मोबाइल डेटा पर चला गया हो। {ssid} से दोबारा जुड़ें, यह पेज फिर खोलें और “फिर से कोशिश करें” दबाएँ। जो फ़ोटो जा चुकी हैं, वे दोबारा नहीं जाएँगी।",
      wedding_wifi: "शादी का Wi-Fi",
      consent_needed: "इन्हें दिखाने की अनुमति के लिए बॉक्स पर टिक करें।",
      thumb_video: "वीडियो",
      thumb_file: "फ़ाइल",
      thumb_photo: "फ़ोटो",
      f_empty: "ख़ाली, छोड़ दिया",
      f_big: "बहुत बड़ी",
      f_retry: "फिर से जुड़ रहा है…",
      f_sent: "भेज दी",
      f_not_sent: "नहीं भेजी गई",
      sending: "भेजा जा रहा है…",
      sending_hint: "यह पेज खुला रखें। बस कुछ सेकंड लगेंगे।",
      sent_title: "भेज दिया!",
      sent_count_one: "1 फ़ाइल लैपटॉप तक पहुँच गई।",
      sent_count_other: "{n} फ़ाइलें लैपटॉप तक पहुँच गईं।",
      thanks: "धन्यवाद! दूल्हा-दुल्हन की टीम इन्हें देखेगी, फिर ये बड़ी स्क्रीन पर आएँगी।",
      thanks_named: "धन्यवाद, {name}! दूल्हा-दुल्हन की टीम इन्हें देखेगी, फिर ये बड़ी स्क्रीन पर आएँगी।",
      not_sent: "{n} नहीं गईं: {reason}।",
      not_sent_reason: "बहुत बड़ी है या फ़ोटो/वीडियो नहीं है",
      paused: "रुका हुआ",
      refused: "लैपटॉप ने यह फ़ाइल नहीं ली।",
      lost: "लैपटॉप से कनेक्शन टूट गया। देखें कि आप अब भी शादी के Wi-Fi पर हैं, फिर “फिर से कोशिश करें” दबाएँ। जो भेजा जा चुका है, वह दोबारा नहीं जाएगा।",
      // welcome page
      welcome: "स्वागत है!",
      welcome_title: "स्वागत",
      welcome_lead: "आप शादी के Wi-Fi पर हैं। यहाँ इंटरनेट नहीं है: यह सिर्फ़ फ़ोटो शेयर करने के लिए है।",
      send_yours: "अपनी फ़ोटो भेजें",
      wv_steps: "<b>यह छोटी विंडो आपकी फ़ोटो नहीं खोल सकती।</b><ol><li>नीचे <b>आगे बढ़ें</b> दबाएँ।</li><li><b>Chrome</b> खोलें और नीचे दिए पते पर जाएँ, या टीवी पर कोड 2 स्कैन करें।</li></ol>",
      continue: "आगे बढ़ें",
      wv_done: "हो गया। यह विंडो अपने-आप बंद हो जाएगी; फिर Chrome खोलें।",
      addr_lead: "शादी का पेज यहाँ है",
      addr_any: "इस Wi-Fi पर किसी भी ब्राउज़र में खुलता है",
      welcome_tip: "अगर यहाँ फ़ोटो चुनते समय गैलरी न खुले, तो यह विंडो बंद करके ऊपर वाला पता अपने ब्राउज़र में खोलें।",
      // gallery page
      send_photos: "फ़ोटो भेजें",
      loading: "लोड हो रहा है…",
      choose_event: "कार्यक्रम चुनें",
      back_to_gallery: "गैलरी पर वापस",
      previous: "पिछली",
      next_item: "अगली",
      gallery_title: "गैलरी",
      gallery_default: "शादी की गैलरी",
      gallery_of: "{couple} · गैलरी",
      g_off_sub: "दूल्हा-दुल्हन जो फ़ोटो शेयर करेंगे, वे यहाँ दिखेंगी।",
      g_off_title: "गैलरी अभी खुली नहीं है",
      g_off_text: "दूल्हा-दुल्हन इसे समारोह के दौरान या बाद में खोलेंगे। यह पेज रखें और बाद में फिर देखें।",
      g_unreachable_title: "गैलरी तक नहीं पहुँच पा रहे",
      g_unreachable_text: "देखें कि आप अब भी शादी के Wi-Fi पर हैं, फिर यह पेज दोबारा लोड करें।",
      g_all: "सभी",
      g_other: "अन्य",
      g_count_one: "दूल्हा-दुल्हन की शेयर की हुई 1 फ़ोटो या वीडियो",
      g_count_other: "दूल्हा-दुल्हन की शेयर की हुई {n} फ़ोटो और वीडियो",
      g_save_all: "सभी {n} फ़ोटो सेव करें ({size})",
      g_ios_zip: "Files में खुलेगा। या एक-एक करके फ़ोटो सेव करें।",
      g_tap: "फ़ोटो पर टैप करके उसे पूरा देखें और सेव करें।",
      g_photo_by: "फ़ोटो: {who}",
      g_video_by: "वीडियो: {who}",
      g_a_guest: "एक मेहमान",
      g_empty_title: "यहाँ अभी कुछ नहीं है",
      g_empty_text: "दूल्हा-दुल्हन ने इस हिस्से की फ़ोटो अभी शेयर नहीं कीं।",
      p_title: "{name} की फ़ोटो",
      p_gone_title: "यह लिंक अब काम नहीं करता",
      p_gone_text: "दूल्हा-दुल्हन ने ये फ़ोटो शेयर करना बंद कर दिया है। नई लिंक के लिए उनसे कहें।",
      g_cant_show: "यह फ़ोटो इस ब्राउज़र में नहीं दिख सकती, पर आप इसे सेव कर सकते हैं।",
      g_save_video: "वीडियो सेव करें",
      g_save_video_size: "वीडियो सेव करें ({size})",
      g_save_photo: "फ़ोन में सेव करें",
      g_ios_tip: "सुझाव: फ़ोटो को दबाकर रखें, फिर Save to Photos दबाएँ।",
      g_like: "यह फ़ोटो पसंद है",
      g_unlike: "आपको यह पसंद है। हटाने के लिए फिर दबाएँ",
      g_like_busy: "थोड़ा धीरे! एक मिनट बाद फिर कोशिश करें।",
      // printed table cards (/print)
      card_kicker: "अपनी खींची फ़ोटो हमारे साथ शेयर करें",
      card_title: "अपनी फ़ोटो बड़ी स्क्रीन पर दिखाएँ",
      card_join: "Wi-Fi से जुड़ें",
      card_join_sub: "फ़ोन के कैमरे से स्कैन करें",
      card_wifi: "Wi-Fi: {name}",
      card_pass: "पासवर्ड: {pass}",
      card_nopass: "पासवर्ड नहीं चाहिए",
      card_open: "पेज खोलें",
      card_open_sub: "स्कैन करें, या किसी भी ब्राउज़र में लिखें",
      card_send: "भेजें",
      card_send_text: "अपनी फ़ोटो और वीडियो चुनें। वे पूरी क्वालिटी में जाएँगी और दूल्हा-दुल्हन की टीम के देखने के बाद बड़ी स्क्रीन पर आएँगी।",
      card_tip: "फ़ोन “इंटरनेट नहीं” दिखाए? कोई बात नहीं: जुड़े रहें।",
      card_noapp: "कोई ऐप नहीं · इंटरनेट की ज़रूरत नहीं",
      // "My photos" (/mine)
      mine_title: "मेरी फ़ोटो",
      mine_lead: "इस फ़ोन से आपने जो भेजा, और वह बड़ी स्क्रीन पर है या नहीं।",
      mine_wall_one: "1 बड़ी स्क्रीन पर",
      mine_wall_other: "{n} बड़ी स्क्रीन पर",
      mine_waiting_one: "1 दूल्हा-दुल्हन के देखने के इंतज़ार में",
      mine_waiting_other: "{n} दूल्हा-दुल्हन के देखने के इंतज़ार में",
      mine_hidden_one: "1 नहीं दिखाई जा रही",
      mine_hidden_other: "{n} नहीं दिखाई जा रहीं",
      st_wall: "बड़ी स्क्रीन पर",
      st_waiting: "इंतज़ार में",
      st_hidden: "नहीं दिखाई जा रही",
      mine_hidden_note: "दूल्हा-दुल्हन हर फ़ोटो रखते हैं, पर सभी स्क्रीन पर नहीं जातीं।",
      mine_empty_title: "इस फ़ोन से अभी कुछ नहीं आया",
      mine_empty_text: "इस फ़ोन से भेजी गई फ़ोटो यहाँ दिखेंगी, साथ में यह भी कि वे बड़ी स्क्रीन पर हैं या नहीं।",
      mine_private: "यह सूची सिर्फ़ इसी फ़ोन पर दिखती है।",
      see_mine: "देखें आपकी कौन-सी फ़ोटो स्क्रीन पर हैं",
      find_title: "वे फ़ोटो ढूँढें जिनमें आप हैं",
      find_take: "सेल्फ़ी लें",
      find_forget: "मेरा चेहरा भूल जाएँ",
      find_save: "फ़ोन में सेव करें",
      find_notme: "यह मैं नहीं हूँ",
      find_close: "बंद करें",
      find_found_one: "आप 1 फ़ोटो में हैं। देखने और सेव करने के लिए उस पर टैप करें।",
      find_found_other: "आप {n} फ़ोटो में हैं। देखने और सेव करने के लिए किसी पर भी टैप करें।",
      find_none: "अभी तक आपकी कोई फ़ोटो नहीं मिली। नई फ़ोटो आने पर वे भी देखी जाती हैं, इसलिए बाद में फिर देखें।",
      find_forgot: "हो गया: आपका चेहरा अब नहीं रखा जा रहा।",
      find_error: "नहीं हो पाया। देखें कि आप शादी के वाई-फ़ाई पर हैं, फिर से कोशिश करें।",
      find_tile: "आपकी फ़ोटो",
      find_off: "दूल्हा-दुल्हन ने ‘मुझे ढूँढें’ अभी शुरू नहीं किया है।",
      find_lead3: "तीन छोटी सेल्फ़ी लें (सीधे, फिर दोनों तरफ़ थोड़ा मुड़कर), और दूल्हा-दुल्हन का लैपटॉप शादी की वे फ़ोटो ढूँढ देगा जिनमें आप हैं।",
      find_consent2: "मैं सहमत हूँ: मेरी सेल्फ़ी दूल्हा-दुल्हन के लैपटॉप पर देखी जाएँगी और तुरंत मिटा दी जाएँगी। मेरे चेहरे का सिर्फ़ एक कोड उसी लैपटॉप पर रहेगा, जब तक मैं “मेरा चेहरा भूल जाएँ” न दबाऊँ या शादी के बाद दूल्हा-दुल्हन उसे मिटा न दें। इंटरनेट पर कुछ नहीं जाता।",
      find_start: "शुरू करें",
      find_tip_light: "खिड़की या रोशनी की ओर मुँह करें, उसकी उल्टी ओर नहीं",
      find_tip_alone: "फ़ोटो में सिर्फ़ आप",
      find_tip_close: "फ़ोन हाथ भर की दूरी पर, आँखों की ऊँचाई पर",
      find_tip_clear: "धूप का चश्मा या मास्क नहीं",
      find_again: "फिर से लें",
      find_use: "फिर भी यही लें",
      find_skip: "इसे छोड़ें",
      find_more: "और देखें",
      find_retake_all: "तीनों फिर से लें",
      find_angle_front: "सीधे",
      find_angle_left: "बाएँ",
      find_angle_right: "दाएँ",
      find_pose_front: "सीधे कैमरे की ओर देखें",
      find_pose_left: "सिर थोड़ा बाईं ओर घुमाएँ",
      find_pose_right: "सिर थोड़ा दाईं ओर घुमाएँ",
      find_q_small: "यह फ़ोटो बहुत छोटी है। फ़ोन के कैमरे से लें।",
      find_q_dark: "काफ़ी अँधेरा है। खिड़की या रोशनी की ओर मुँह करके फिर से लें।",
      find_q_blur: "थोड़ी धुँधली लग रही है। फ़ोन स्थिर रखकर फिर से लें।",
      find_sending_left_one: "आपकी सेल्फ़ी भेजी जा रही है…",
      find_sending_left_other: "आपकी सेल्फ़ी भेजी जा रही हैं: {n} बाकी…",
      find_retrying: "अभी बहुत सारी सेल्फ़ी आ रही हैं। {s} सेकंड में फिर कोशिश होगी…",
      find_offline: "दूल्हा-दुल्हन के लैपटॉप से जुड़ नहीं पा रहे। फिर कोशिश हो रही है…",
      find_queue_one: "कतार में: आपसे पहले 1 सेल्फ़ी।",
      find_queue_other: "कतार में: आपसे पहले {n} सेल्फ़ी।",
      find_reading: "लैपटॉप आपकी सेल्फ़ी देख रहा है…",
      find_retry: "आपकी सेल्फ़ी अभी काम नहीं आ सकीं। नीचे देखें, और जिन पर निशान है उन्हें फिर से लें।",
      find_v_ok: "✓ ठीक है",
      find_v_waiting: "देखी जा रही है…",
      find_v_noface: "चेहरा नहीं मिला",
      find_v_small: "चेहरा बहुत छोटा: फ़ोन थोड़ा पास रखें",
      find_v_many: "कोई और भी है: सिर्फ़ आप, कृपया",
      find_v_mismatch: "आपकी बाकी सेल्फ़ी जैसी नहीं लगती",
      find_retake: "फिर से लें",
      find_add: "जोड़ें",
      change: "बदलें",
      g_profile: "आपकी प्रोफ़ाइल",
      g_help: "मदद",
      g_close: "बंद करें",
      g_tabs: "पेज",
      tab_send: "भेजें",
      tab_mine: "मेरी फ़ोटो",
      tab_find: "मुझे ढूँढें",
      tab_gallery: "गैलरी",
      p_name: "आपका नाम",
      p_name_ph: "जैसे रिया",
      p_name_hint: "हर फ़ोटो के साथ जाता है, ताकि दूल्हा-दुल्हन जानें किसने ली। इसी फ़ोन पर रहता है।",
      p_lang: "भाषा",
      p_find_none: "अभी शुरू नहीं किया",
      p_find_ready_one: "1 सेल्फ़ी रखी है",
      p_find_ready_other: "{n} सेल्फ़ी रखी हैं",
      p_find_wait: "आपकी सेल्फ़ी देखी जा रही हैं…",
      p_find_retry: "एक सेल्फ़ी फिर से लेनी है",
      p_find_setup: "शुरू करें",
      p_find_update: "बदलें",
      p_forget: "मेरा चेहरा भूल जाएँ",
      p_forgot: "हो गया: आपका चेहरा अब नहीं रखा जा रहा।",
      p_tour: "स्वागत परिचय फिर से देखें",
      p_private: "आपका नाम और भाषा इसी फ़ोन पर रहते हैं। ‘मुझे ढूँढें’ आपके चेहरे का एक कोड दूल्हा-दुल्हन के लैपटॉप पर रखता है, कभी ऑनलाइन नहीं।",
      onb_for: "आपको आमंत्रित करते हैं",
      onb_hello_lead: "शादी की फ़ोटो बड़ी स्क्रीन पर भेजें, और वे फ़ोटो ढूँढें जिनमें आप हैं।",
      onb_lang: "अपनी भाषा चुनें",
      onb_name_title: "आपका नाम क्या है?",
      onb_name_lead: "यह आपकी फ़ोटो के साथ जाता है, ताकि दूल्हा-दुल्हन जानें किसने ली। इसी फ़ोन पर रहेगा: फिर से लिखना नहीं पड़ेगा।",
      onb_how_title: "यह कैसे काम करता है",
      onb_how_send: "फ़ोटो और वीडियो चुनें। वे पूरी क्वालिटी में जाते हैं।",
      onb_how_check: "दूल्हा-दुल्हन की टीम उन्हें देखती है, फिर वे बड़ी स्क्रीन पर आती हैं।",
      onb_how_mine: "आपकी फ़ोटो कहाँ हैं, ‘मेरी फ़ोटो’ में देखें।",
      onb_how_wifi: "इंटरनेट की ज़रूरत नहीं। फ़ोन “इंटरनेट नहीं” कहे तब भी शादी के वाई-फ़ाई पर रहें।",
      onb_find_title: "वे फ़ोटो ढूँढें जिनमें आप हैं",
      onb_find_lead: "तीन छोटी सेल्फ़ी लें और दूल्हा-दुल्हन का लैपटॉप शादी की फ़ोटो में आपको ढूँढ देगा। अभी, या बाद में कभी भी प्रोफ़ाइल से।",
      onb_find_now: "अभी शुरू करें",
      onb_later: "बाद में",
      onb_start: "भेजना शुरू करें",
      onb_next: "आगे",
      onb_back: "पीछे",
      onb_skip: "छोड़ें",
      sending_as: "<b>{name}</b> के नाम से भेज रहे हैं"
    }
  };

  var fallback = "en";      // the couple's choice, from /api/info
  var listeners = [];
  var switchers = [];

  function valid(l) { return Object.prototype.hasOwnProperty.call(S, l) ? l : ""; }
  function stored() { try { return valid(localStorage.getItem(STORE_KEY) || ""); } catch (e) { return ""; } }
  function lang() { return stored() || fallback; }
  function esc(v) {
    return String(v).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[c]; });
  }
  function raw(key) {
    var s = S[lang()][key];
    return s == null ? (S.en[key] == null ? key : S.en[key]) : s;
  }
  function fill(str, vars, html) {
    return str.replace(/\{(\w+)\}/g, function (m, k) {
      if (!vars || vars[k] == null) return m;
      return html ? esc(vars[k]) : String(vars[k]);
    });
  }
  // Plain text: use with textContent.
  function t(key, vars) { return fill(raw(key), vars, false); }
  // Plain text in a given language, whatever this page shows (the printed cards).
  function tIn(l, key, vars) {
    var s = S[valid(l) || "en"][key];
    return fill(s == null ? (S.en[key] == null ? key : S.en[key]) : s, vars, false);
  }
  // Counted text: key_one for 1, key_other otherwise; {n} is the count.
  function n(key, count, vars) {
    var v = {}; for (var k in vars || {}) v[k] = vars[k];
    v.n = count;
    return t(key + (count === 1 ? "_one" : "_other"), v);
  }
  // Markup from our strings, with the vars escaped.
  function html(el, key, vars) { el.innerHTML = fill(raw(key), vars, true); }

  // Swap static text. The English is whatever the HTML had the first time.
  function swap(el, attr, key) {
    var keep = "_chgEn" + (attr || "");
    if (el[keep] === undefined) el[keep] = attr ? el.getAttribute(attr) : el.innerHTML;
    var L = lang(), s = L === "en" ? null : S[L][key];
    var v = s == null ? el[keep] : s;
    if (attr) el.setAttribute(attr, v); else el.innerHTML = v;
  }
  function apply() {
    document.documentElement.lang = lang();
    Array.prototype.forEach.call(document.querySelectorAll("[data-i18n]"), function (el) { swap(el, "", el.getAttribute("data-i18n")); });
    Array.prototype.forEach.call(document.querySelectorAll("[data-i18n-ph]"), function (el) { swap(el, "placeholder", el.getAttribute("data-i18n-ph")); });
    Array.prototype.forEach.call(document.querySelectorAll("[data-i18n-aria]"), function (el) { swap(el, "aria-label", el.getAttribute("data-i18n-aria")); });
    switchers.forEach(function (box) {
      Array.prototype.forEach.call(box.children, function (b) { b.setAttribute("aria-pressed", String(b.dataset.lang === lang())); });
    });
  }
  function changed() { apply(); listeners.forEach(function (fn) { try { fn(lang()); } catch (e) {} }); }

  // The guest's own choice on this phone.
  function set(l) {
    if (!valid(l) || l === lang()) return;
    try { localStorage.setItem(STORE_KEY, l); } catch (e) {}
    changed();
  }
  // The couple's default from Settings; a guest's own choice still wins.
  function setDefault(l) {
    var before = lang();
    fallback = valid(l) || "en";
    if (lang() !== before) changed();
  }

  // A row of three buttons, each in its own script, so anyone can find theirs.
  function mount(box) {
    box.setAttribute("role", "group");
    box.setAttribute("aria-label", "Language · ভাষা · भाषा");
    box.innerHTML = "";
    LANGS.forEach(function (p) {
      var b = document.createElement("button");
      b.type = "button"; b.dataset.lang = p[0]; b.lang = p[0]; b.textContent = p[1];
      b.addEventListener("click", function () { set(p[0]); });
      box.appendChild(b);
    });
    switchers.push(box);
    apply();
  }

  var css = document.createElement("style");
  css.textContent = ".chg-langs{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}" +
    ".chg-langs button{min-height:44px;padding:0 14px;border-radius:999px;border:1px solid rgba(247,241,230,.35);background:transparent;color:#F7F1E6;" +
    "font:600 15px system-ui,-apple-system,\"Segoe UI\",Roboto,\"Noto Sans\",\"Noto Sans Bengali\",\"Noto Sans Devanagari\",sans-serif;cursor:pointer}" +
    ".chg-langs button[aria-pressed=true]{background:#F2A93B;border-color:#F2A93B;color:#121730}" +
    ".chg-langs button:focus-visible{outline:2px dashed #F2A93B;outline-offset:3px}";
  document.head.appendChild(css);

  window.I18N = {
    t: t, tIn: tIn, n: n, html: html, lang: lang, set: set, setDefault: setDefault, apply: apply, mount: mount,
    locale: function () { return LOCALE[lang()]; },
    onChange: function (fn) { listeners.push(fn); },
    _strings: S  // for the tests
  };
})();

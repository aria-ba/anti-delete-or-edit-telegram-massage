# Telethon Deleted/Edited Message Logger

A Telegram **userbot** built with **Telethon** that monitors incoming messages, stores message metadata and media, and notifies you when messages are **deleted** or **edited**.  
Reports are sent to **Saved Messages** (`me`).

---

## ✨ Features

- Tracks incoming Telegram messages
- Stores:
  - message text
  - date/time
  - sender name
  - chat label
  - downloaded media path
- Detects:
  - **deleted messages**
  - **edited messages**
- Sends detailed reports to Saved Messages
- Downloads and attaches media when available
- Automatically cleans old cached message data

---

## 🛠 Requirements

- Python 3.10+
- A Telegram account
- `api_id` and `api_hash` from [my.telegram.org](https://my.telegram.org)
- Telethon

---

## 📦 Installation

Clone the repository:
```bash
git clone https://github.com/your-username/your-repo-name.git
cd your-repo-name

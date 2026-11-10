from fastapi import FastAPI
from fastapi.responses import HTMLResponse
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timezone, timedelta
import jpholiday

app = FastAPI()
JST = timezone(timedelta(hours=+9), 'JST')

# ==========================================
# 0. 移動時間（徒歩分数）の設定
# ==========================================
WALK_TIME_STATION = 15  # 池田駅まで徒歩15分
WALK_TIME_BUS = 5       # バス停（五月山公園・大広寺）まで徒歩5分

# ==========================================
# 1. 時刻表データ（公式テキスト完全照合版）
# ==========================================
TIMETABLE = {
    "umeda": {
        "weekday": [
            "04:30", "04:41", "04:59",
            "05:20", "05:40", "05:52",
            "06:00::急行", "06:03", "06:09", "06:15", "06:19::急行", "06:25", "06:28::急行",
            "06:33", "06:36::急行", "06:39", "06:41::通勤特急", "06:43::急行", "06:46", "06:48",
            "06:52::直通特急", "06:54::準急", "06:56",
            "07:00::通勤特急", "07:03::準急", "07:05", "07:08::直通特急", "07:10::急行", "07:13",
            "07:16::通勤特急", "07:18::準急", "07:21", "07:24::直通特急", "07:27::急行",
            "07:32::通勤特急", "07:35::準急", "07:38", "07:41::直通特急", "07:44::急行",
            "07:49::通勤特急", "07:52::準急", "07:55", "07:58::直通特急",
            "08:01::急行", "08:06::通勤特急", "08:09::準急", "08:11", "08:15::直通特急", "08:18::急行",
            "08:20", "08:23::通勤特急", "08:26::準急", "08:29", "08:32::直通特急", "08:36::急行",
            "08:38", "08:45::急行", "08:48", "08:55::急行", "08:58",
            "09:05::急行", "09:08", "09:15::急行", "09:17", "09:25::急行", "09:28",
            "09:35::急行", "09:38", "09:45::急行", "09:48", "09:55::急行", "09:58",
            "10:05::急行", "10:08", "10:15::急行", "10:18", "10:25::急行", "10:28",
            "10:35::急行", "10:38", "10:45::急行", "10:48", "10:55::急行", "10:58",
            "11:05::急行", "11:08", "11:15::急行", "11:18", "11:25::急行", "11:28",
            "11:35::急行", "11:38", "11:45::急行", "11:48", "11:55::急行", "11:58",
            "12:05::急行", "12:08", "12:15::急行", "12:18", "12:25::急行", "12:28",
            "12:35::急行", "12:38", "12:45::急行", "12:48", "12:55::急行", "12:58",
            "13:05::急行", "13:08", "13:15::急行", "13:18", "13:25::急行", "13:28",
            "13:35::急行", "13:38", "13:45::急行", "13:48", "13:55::急行", "13:58",
            "14:05::急行", "14:08", "14:15::急行", "14:18", "14:25::急行", "14:28",
            "14:35::急行", "14:38", "14:45::急行", "14:48", "14:55::急行", "14:58",
            "15:05::急行", "15:08", "15:15::急行", "15:18", "15:25::急行", "15:28",
            "15:35::急行", "15:38", "15:45::急行", "15:48", "15:55::急行", "15:58",
            "16:05::急行", "16:08", "16:15::急行", "16:18", "16:25::急行", "16:28",
            "16:35::急行", "16:38", "16:45::急行", "16:48", "16:55::急行", "16:58",
            "17:02", "17:05::急行", "17:08", "17:12", "17:15::急行", "17:18",
            "17:22", "17:25::急行", "17:28", "17:32", "17:35::急行", "17:38",
            "17:42", "17:45::急行", "17:48", "17:52", "17:55::急行", "17:58",
            "18:03", "18:06::急行", "18:10", "18:14", "18:18::急行", "18:20",
            "18:24", "18:28::急行", "18:30", "18:34", "18:38::急行", "18:40",
            "18:44", "18:48::急行", "18:50", "18:54", "18:58::急行",
            "19:00", "19:04", "19:08::急行", "19:11", "19:14", "19:18::急行",
            "19:20", "19:24", "19:28::急行", "19:32", "19:34", "19:38::急行",
            "19:40", "19:47::急行", "19:51", "19:57::急行",
            "20:00", "20:07::急行", "20:11", "20:17::急行", "20:20", "20:27::急行",
            "20:31", "20:37::急行", "20:40", "20:47::急行", "20:50", "20:57::急行",
            "21:02", "21:11::急行", "21:13", "21:22::急行", "21:25", "21:33::急行",
            "21:37", "21:45::急行", "21:49", "21:57::急行",
            "22:01", "22:09::急行", "22:13", "22:21::急行", "22:25", "22:33::急行",
            "22:37", "22:45::急行", "22:48",
            "23:01::急行", "23:04", "23:15::急行", "23:18", "23:25", "23:40", "23:55:豊中:普通"
        ],
        "weekend": [
            "04:30", "04:41", "04:59",
            "05:20", "05:40", "05:52",
            "06:00", "06:14", "06:21::急行", "06:24", "06:35::急行", "06:37", "06:44::急行", "06:47", "06:54::急行", "06:57",
            "07:05::急行", "07:07", "07:14::急行", "07:17", "07:24::急行", "07:27", "07:34::急行", "07:37", "07:44::急行", "07:47", "07:54::急行", "07:57",
            "08:04::急行", "08:07", "08:14::急行", "08:17", "08:24::急行", "08:27", "08:34::急行", "08:37", "08:44::急行", "08:47", "08:55::急行", "08:58",
            "09:05::急行", "09:08", "09:14::急行", "09:17", "09:25::急行", "09:28", "09:35::急行", "09:38", "09:45::急行", "09:48", "09:55::急行", "09:58",
            "10:05::急行", "10:08", "10:15::急行", "10:18", "10:25::急行", "10:28", "10:35::急行", "10:38", "10:45::急行", "10:48", "10:55::急行", "10:58",
            "11:05::急行", "11:08", "11:15::急行", "11:18", "11:25::急行", "11:28", "11:35::急行", "11:38", "11:45::急行", "11:48", "11:55::急行", "11:58",
            "12:05::急行", "12:08", "12:15::急行", "12:18", "12:25::急行", "12:28", "12:35::急行", "12:38", "12:45::急行", "12:48", "12:55::急行", "12:58",
            "13:05::急行", "13:08", "13:15::急行", "13:18", "13:25::急行", "13:28", "13:35::急行", "13:38", "13:45::急行", "13:48", "13:55::急行", "13:58",
            "14:05::急行", "14:08", "14:15::急行", "14:18", "14:25::急行", "14:28", "14:35::急行", "14:38", "14:45::急行", "14:48", "14:55::急行", "14:58",
            "15:05::急行", "15:08", "15:15::急行", "15:18", "15:25::急行", "15:28", "15:35::急行", "15:38", "15:45::急行", "15:48", "15:55::急行", "15:58",
            "16:05::急行", "16:08", "16:15::急行", "16:18", "16:25::急行", "16:28", "16:35::急行", "16:38", "16:45::急行", "16:48", "16:55::急行", "16:58",
            "17:05::急行", "17:08", "17:15::急行", "17:18", "17:25::急行", "17:28", "17:35::急行", "17:38", "17:45::急行", "17:48", "17:55::急行", "17:58",
            "18:05::急行", "18:08", "18:15::急行", "18:18", "18:25::急行", "18:28", "18:35::急行", "18:38", "18:45::急行", "18:48", "18:55::急行",
            "19:00", "19:06::急行", "19:13", "19:20::急行", "19:25", "19:32::急行", "19:37", "19:44::急行", "19:49", "19:56::急行",
            "20:01", "20:08::急行", "20:13", "20:20::急行", "20:25", "20:32::急行", "20:37", "20:44::急行", "20:48", "20:55::急行",
            "21:00", "21:07::急行", "21:13", "21:20::急行", "21:25", "21:32::急行", "21:41", "21:50::急行", "21:54",
            "22:05::急行", "22:09", "22:20::急行", "22:24", "22:30", "22:40", "22:48", "22:55",
            "23:03", "23:10", "23:18", "23:25", "23:40", "23:55:豊中:普通"
        ]
    },
    "takarazuka": {
        "weekday": [
            "05:04", "05:25", "05:45",
            "06:05", "06:14", "06:25", "06:38", "06:49::急行", "06:58",
            "07:05::急行", "07:07:雲雀丘花屋敷:普通", "07:15::急行", "07:24::急行", "07:27:雲雀丘花屋敷:普通",
            "07:30::急行", "07:40::急行", "07:47:雲雀丘花屋敷:普通", "07:50::急行", "07:58::急行",
            "08:04:雲雀丘花屋敷:普通", "08:07::急行", "08:15::急行", "08:18:雲雀丘花屋敷:普通", "08:23::急行",
            "08:27:雲雀丘花屋敷:普通", "08:30::急行", "08:34:雲雀丘花屋敷:普通", "08:37:川西能勢口:普通",
            "08:39::急行", "08:44:雲雀丘花屋敷:普通", "08:47::急行", "08:51:雲雀丘花屋敷:普通",
            "08:53:雲雀丘花屋敷:普通", "08:56::急行",
            "09:01:雲雀丘花屋敷:普通", "09:04::急行", "09:07:雲雀丘花屋敷:普通", "09:10:雲雀丘花屋敷:普通",
            "09:12::急行", "09:18:川西能勢口:普通", "09:20::急行", "09:24:雲雀丘花屋敷:普通",
            "09:27:雲雀丘花屋敷:普通", "09:29::急行", "09:34:雲雀丘花屋敷:普通", "09:36:雲雀丘花屋敷:普通",
            "09:39::急行", "09:46:雲雀丘花屋敷:普通", "09:49::急行", "09:56:雲雀丘花屋敷:普通", "09:59::急行",
            "10:06:雲雀丘花屋敷:普通", "10:09::急行", "10:16:雲雀丘花屋敷:普通", "10:19::急行",
            "10:26:雲雀丘花屋敷:普通", "10:29::急行", "10:36:雲雀丘花屋敷:普通", "10:39::急行",
            "10:46:雲雀丘花屋敷:普通", "10:49::急行", "10:56:雲雀丘花屋敷:普通", "10:59::急行",
            "11:06:雲雀丘花屋敷:普通", "11:09::急行", "11:16:雲雀丘花屋敷:普通", "11:19::急行",
            "11:26:雲雀丘花屋敷:普通", "11:29::急行", "11:36:雲雀丘花屋敷:普通", "11:39::急行",
            "11:46:雲雀丘花屋敷:普通", "11:49::急行", "11:56:雲雀丘花屋敷:普通", "11:59::急行",
            "12:06:雲雀丘花屋敷:普通", "12:09::急行", "12:16:雲雀丘花屋敷:普通", "12:19::急行",
            "12:26:雲雀丘花屋敷:普通", "12:29::急行", "12:36:雲雀丘花屋敷:普通", "12:39::急行",
            "12:46:雲雀丘花屋敷:普通", "12:49::急行", "12:56:雲雀丘花屋敷:普通", "12:59::急行",
            "13:06:雲雀丘花屋敷:普通", "13:09::急行", "13:16:雲雀丘花屋敷:普通", "13:19::急行",
            "13:26:雲雀丘花屋敷:普通", "13:29::急行", "13:36:雲雀丘花屋敷:普通", "13:39::急行",
            "13:46:雲雀丘花屋敷:普通", "13:49::急行", "13:56:雲雀丘花屋敷:普通", "13:59::急行",
            "14:06:雲雀丘花屋敷:普通", "14:09::急行", "14:16:雲雀丘花屋敷:普通", "14:19::急行",
            "14:26:雲雀丘花屋敷:普通", "14:29::急行", "14:36:雲雀丘花屋敷:普通", "14:39::急行",
            "14:46:雲雀丘花屋敷:普通", "14:49::急行", "14:56:雲雀丘花屋敷:普通", "14:59::急行",
            "15:06:雲雀丘花屋敷:普通", "15:09::急行", "15:16:雲雀丘花屋敷:普通", "15:19::急行",
            "15:26:雲雀丘花屋敷:普通", "15:29::急行", "15:36:雲雀丘花屋敷:普通", "15:39::急行",
            "15:46:雲雀丘花屋敷:普通", "15:49::急行", "15:56:雲雀丘花屋敷:普通", "15:59::急行",
            "16:06:雲雀丘花屋敷:普通", "16:09::急行", "16:16:雲雀丘花屋敷:普通", "16:19::急行",
            "16:26:雲雀丘花屋敷:普通", "16:29::急行", "16:36:雲雀丘花屋敷:普通", "16:39::急行",
            "16:46:雲雀丘花屋敷:普通", "16:49::急行", "16:56:雲雀丘花屋敷:普通", "16:59::急行",
            "17:06:雲雀丘花屋敷:普通", "17:09::急行", "17:16:雲雀丘花屋敷:普通", "17:19::急行",
            "17:27:雲雀丘花屋敷:普通", "17:29::急行", "17:37:雲雀丘花屋敷:普通", "17:39::急行",
            "17:47:雲雀丘花屋敷:普通", "17:49::急行", "17:57:川西能勢口:普通", "17:59::急行",
            "18:07:雲雀丘花屋敷:普通", "18:10::急行", "18:12:川西能勢口:普通", "18:15::通勤急行", "18:18:日生中央:直通特急",
            "18:22:川西能勢口:普通", "18:25::通勤急行", "18:30:雲雀丘花屋敷:急行", "18:32:川西能勢口:普通", "18:35::通勤急行",
            "18:38:日生中央:直通特急", "18:42:川西能勢口:普通", "18:45::通勤急行", "18:50:雲雀丘花屋敷:急行", "18:52:川西能勢口:普通",
            "18:55::通勤急行", "18:58:日生中央:直通特急",
            "19:02:川西能勢口:普通", "19:05::通勤急行", "19:10:雲雀丘花屋敷:急行", "19:12:川西能勢口:普通", "19:15::通勤急行",
            "19:18:日生中央:直通特急", "19:22:川西能勢口:普通", "19:25::通勤急行", "19:30:雲雀丘花屋敷:急行", "19:32:川西能勢口:普通",
            "19:35::通勤急行", "19:38:日生中央:直通特急", "19:42:川西能勢口:普通", "19:45::通勤急行", "19:50:雲雀丘花屋敷:急行",
            "19:52:雲雀丘花屋敷:普通", "19:55::通勤急行", "19:58:日生中央:直通特急",
            "20:02:雲雀丘花屋敷:普通", "20:05::通勤急行", "20:10:雲雀丘花屋敷:急行", "20:12:雲雀丘花屋敷:普通", "20:15::通勤急行",
            "20:18:日生中央:直通特急", "20:22:雲雀丘花屋敷:普通", "20:25::通勤急行", "20:30::急行", "20:32:雲雀丘花屋敷:普通",
            "20:40::急行", "20:42:雲雀丘花屋敷:普通", "20:47:雲雀丘花屋敷:普通", "20:49::急行", "20:57:雲雀丘花屋敷:普通", "20:59::急行",
            "21:07:雲雀丘花屋敷:普通", "21:09::急行", "21:17:雲雀丘花屋敷:普通", "21:20::急行",
            "21:27:雲雀丘花屋敷:普通", "21:31::急行", "21:39:雲雀丘花屋敷:普通", "21:43::急行",
            "21:51:雲雀丘花屋敷:普通", "21:55::急行",
            "22:03:雲雀丘花屋敷:普通", "22:07::急行", "22:15:雲雀丘花屋敷:普通", "22:19::急行",
            "22:27:雲雀丘花屋敷:普通", "22:31::急行", "22:39:雲雀丘花屋敷:普通", "22:43::急行",
            "22:51:雲雀丘花屋敷:普通", "22:55::急行",
            "23:03:雲雀丘花屋敷:普通", "23:07::急行", "23:15:雲雀丘花屋敷:普通", "23:19::急行",
            "23:27:雲雀丘花屋敷:普通", "23:34::急行", "23:39:雲雀丘花屋敷:普通", "23:45:雲雀丘花屋敷:普通", "23:49::急行",
            "00:00:雲雀丘花屋敷:普通", "00:04::急行", "00:15:雲雀丘花屋敷:普通", "00:25:雲雀丘花屋敷:普通", "00:35:雲雀丘花屋敷:普通"
        ],
        "weekend": [
            "05:04", "05:25", "05:45",
            "06:05", "06:17", "06:25", "06:40", "06:50:雲雀丘花屋敷:普通", "06:53::急行",
            "07:00:雲雀丘花屋敷:普通", "07:07::急行", "07:14:雲雀丘花屋敷:普通", "07:19::急行",
            "07:26:雲雀丘花屋敷:普通", "07:29::急行", "07:36:雲雀丘花屋敷:普通", "07:39::急行",
            "07:46:雲雀丘花屋敷:普通", "07:49::急行", "07:56:雲雀丘花屋敷:普通", "07:59::急行",
            "08:06:雲雀丘花屋敷:普通", "08:09::急行", "08:16:雲雀丘花屋敷:普通", "08:19::急行",
            "08:26:雲雀丘花屋敷:普通", "08:29::急行", "08:36:雲雀丘花屋敷:普通", "08:39::急行",
            "08:46:雲雀丘花屋敷:普通", "08:49::急行", "08:56:雲雀丘花屋敷:普通", "08:59::急行",
            "09:06:雲雀丘花屋敷:普通", "09:09::急行", "09:16:雲雀丘花屋敷:普通", "09:19::急行",
            "09:26:雲雀丘花屋敷:普通", "09:29::急行", "09:36:雲雀丘花屋敷:普通", "09:39::急行",
            "09:46:雲雀丘花屋敷:普通", "09:49::急行", "09:56:雲雀丘花屋敷:普通", "09:59::急行",
            "10:06:雲雀丘花屋敷:普通", "10:09::急行", "10:16:雲雀丘花屋敷:普通", "10:19::急行",
            "10:26:雲雀丘花屋敷:普通", "10:29::急行", "10:36:雲雀丘花屋敷:普通", "10:39::急行",
            "10:46:雲雀丘花屋敷:普通", "10:49::急行", "10:56:雲雀丘花屋敷:普通", "10:59::急行",
            "11:06:雲雀丘花屋敷:普通", "11:09::急行", "11:16:雲雀丘花屋敷:普通", "11:19::急行",
            "11:26:雲雀丘花屋敷:普通", "11:29::急行", "11:36:雲雀丘花屋敷:普通", "11:39::急行",
            "11:46:雲雀丘花屋敷:普通", "11:49::急行", "11:56:雲雀丘花屋敷:普通", "11:59::急行",
            "12:06:雲雀丘花屋敷:普通", "12:09::急行", "12:16:雲雀丘花屋敷:普通", "12:19::急行",
            "12:26:雲雀丘花屋敷:普通", "12:29::急行", "12:36:雲雀丘花屋敷:普通", "12:39::急行",
            "12:46:雲雀丘花屋敷:普通", "12:49::急行", "12:56:雲雀丘花屋敷:普通", "12:59::急行",
            "13:06:雲雀丘花屋敷:普通", "13:09::急行", "13:16:雲雀丘花屋敷:普通", "13:19::急行",
            "13:26:雲雀丘花屋敷:普通", "13:29::急行", "13:36:雲雀丘花屋敷:普通", "13:39::急行",
            "13:46:雲雀丘花屋敷:普通", "13:49::急行", "13:56:雲雀丘花屋敷:普通", "13:59::急行",
            "14:06:雲雀丘花屋敷:普通", "14:09::急行", "14:16:雲雀丘花屋敷:普通", "14:19::急行",
            "14:26:雲雀丘花屋敷:普通", "14:29::急行", "14:36:雲雀丘花屋敷:普通", "14:39::急行",
            "14:46:雲雀丘花屋敷:普通", "14:49::急行", "14:56:雲雀丘花屋敷:普通", "14:59::急行",
            "15:06:雲雀丘花屋敷:普通", "15:09::急行", "15:16:雲雀丘花屋敷:普通", "15:19::急行",
            "15:26:雲雀丘花屋敷:普通", "15:29::急行", "15:36:雲雀丘花屋敷:普通", "15:39::急行",
            "15:46:雲雀丘花屋敷:普通", "15:49::急行", "15:56:雲雀丘花屋敷:普通", "15:59::急行",
            "16:06:雲雀丘花屋敷:普通", "16:09::急行", "16:16:雲雀丘花屋敷:普通", "16:19::急行",
            "16:26:雲雀丘花屋敷:普通", "16:29::急行", "16:36:雲雀丘花屋敷:普通", "16:39::急行",
            "16:46:雲雀丘花屋敷:普通", "16:49::急行", "16:56:雲雀丘花屋敷:普通", "16:59::急行",
            "17:06:雲雀丘花屋敷:普通", "17:09::急行", "17:16:雲雀丘花屋敷:普通", "17:19::急行",
            "17:26:雲雀丘花屋敷:普通", "17:29::急行", "17:36:雲雀丘花屋敷:普通", "17:39::急行",
            "17:46:雲雀丘花屋敷:普通", "17:49::急行", "17:56:雲雀丘花屋敷:普通", "17:59::急行",
            "18:06:雲雀丘花屋敷:普通", "18:09::急行", "18:16:雲雀丘花屋敷:普通", "18:19::急行",
            "18:26:雲雀丘花屋敷:普通", "18:29::急行", "18:36:雲雀丘花屋敷:普通", "18:39::急行",
            "18:46:雲雀丘花屋敷:普通", "18:49::急行", "18:56:雲雀丘花屋敷:普通",
            "19:06:雲雀丘花屋敷:普通", "19:09::急行", "19:16:雲雀丘花屋敷:普通", "19:19::急行",
            "19:26:雲雀丘花屋敷:普通", "19:31::急行", "19:38:雲雀丘花屋敷:普通", "19:43::急行",
            "19:50:雲雀丘花屋敷:普通", "19:55::急行",
            "20:02:雲雀丘花屋敷:普通", "20:07::急行", "20:14:雲雀丘花屋敷:普通", "20:19::急行",
            "20:26:雲雀丘花屋敷:普通", "20:31::急行", "20:38:雲雀丘花屋敷:普通", "20:43::急行",
            "20:50:雲雀丘花屋敷:普通", "20:55::急行",
            "21:02:雲雀丘花屋敷:普通", "21:07::急行", "21:14:雲雀丘花屋敷:普通", "21:19::急行",
            "21:26:雲雀丘花屋敷:普通", "21:31::急行", "21:38:雲雀丘花屋敷:普通", "21:43::急行",
            "21:50:雲雀丘花屋敷:普通", "21:55::急行",
            "22:07::急行", "22:14:雲雀丘花屋敷:普通", "22:19::急行", "22:30:雲雀丘花屋敷:普通",
            "22:34::急行", "22:45:雲雀丘花屋敷:普通", "22:49::急行",
            "23:00:雲雀丘花屋敷:普通", "23:04::急行", "23:15:雲雀丘花屋敷:普通", "23:19::急行",
            "23:30:雲雀丘花屋敷:普通", "23:34::急行", "23:45:雲雀丘花屋敷:普通", "23:49::急行",
            "00:00:雲雀丘花屋敷:普通", "00:04::急行", "00:15:雲雀丘花屋敷:普通", "00:25:雲雀丘花屋敷:普通",
            "00:35:雲雀丘花屋敷:普通"
        ]
    },
    "bus_ikeda": {
        "weekday": [
            "05:47", "06:07", "06:27", "06:45", "06:55",
            "07:05", "07:15", "07:25", "07:35", "07:45", "07:59",
            "08:13", "08:26", "08:40", "08:58",
            "09:18", "09:38", "09:58",
            "10:18", "10:42", "10:54",
            "11:18", "11:42", "11:54",
            "12:18", "12:42", "12:54",
            "13:18", "13:42", "13:54",
            "14:18", "14:42", "14:54",
            "15:18", "15:42", "15:54",
            "16:18", "16:38", "16:58",
            "17:18", "17:38", "17:58",
            "18:18", "18:38", "18:58",
            "19:18", "19:42",
            "20:18",
            "21:18",
            "22:18"
        ],
        "weekend": [
            "06:09", "06:44",
            "07:13", "07:38", "07:58",
            "08:18", "08:38", "08:58",
            "09:18", "09:38", "09:58",
            "10:18", "10:42", "10:54",
            "11:18", "11:42", "11:54",
            "12:18", "12:42", "12:54",
            "13:18", "13:42", "13:54",
            "14:18", "14:42", "14:54",
            "15:18", "15:42", "15:54",
            "16:18", "16:42", "16:54",
            "17:18", "17:48",
            "18:18", "18:48",
            "19:18", "19:48",
            "20:18", "20:48",
            "21:18", "21:48",
            "22:28"
        ]
    },
    "bus_ishibashi": {
        "weekday": [
            "06:05:ダイハツ本社前", "06:15", "06:25:大阪国際空港", "06:35", "06:45", "06:55",
            "07:05:ダイハツ本社前", "07:12", "07:19", "07:26", "07:33", "07:41", "07:53", "07:58",
            "08:05:ダイハツ本社前", "08:17", "08:29:井口堂", "08:41", "08:53",
            "09:05:ダイハツ本社前", "09:17", "09:29:井口堂", "09:41", "09:53",
            "10:05:大阪国際空港", "10:17", "10:29:井口堂", "10:41", "10:53",
            "11:05:ダイハツ本社前", "11:17", "11:29:井口堂", "11:41", "11:53",
            "12:05:大阪国際空港", "12:17", "12:29:井口堂", "12:41", "12:53",
            "13:05:ダイハツ本社前", "13:17", "13:29:井口堂", "13:41", "13:53",
            "14:05:大阪国際空港", "14:17", "14:29:井口堂", "14:41", "14:53",
            "15:05:ダイハツ本社前", "15:17", "15:29:井口堂", "15:41", "15:53",
            "16:05:大阪国際空港", "16:17", "16:29:井口堂", "16:40", "16:50",
            "17:00:大阪国際空港", "17:10:ダイハツ本社前", "17:20", "17:30:井口堂", "17:40", "17:50",
            "18:00:大阪国際空港", "18:10:ダイハツ本社前", "18:20", "18:25", "18:30:井口堂", "18:40:井口堂", "18:45", "18:50",
            "19:00:井口堂", "19:05", "19:10:ダイハツ本社前", "19:20", "19:25", "19:30", "19:40:井口堂", "19:45", "19:50:井口堂",
            "20:00", "20:05", "20:10:井口堂", "20:20:井口堂", "20:30", "20:40:井口堂", "20:50:井口堂",
            "21:00", "21:10", "21:20", "21:32", "21:44", "21:56:井口堂",
            "22:08", "22:17", "22:20:井口堂", "22:35", "22:37:井口堂", "22:55:井口堂",
            "23:08", "23:20:井口堂", "23:35:井口堂"
        ],
        "weekend": [
            "06:05:ダイハツ本社前", "06:20", "06:25:大阪国際空港", "06:35", "06:45", "06:50",
            "07:05:ダイハツ本社前", "07:20", "07:35", "07:50",
            "08:05:ダイハツ本社前", "08:17", "08:29:井口堂", "08:41", "08:53",
            "09:05:ダイハツ本社前", "09:17", "09:29:井口堂", "09:41", "09:53",
            "10:05:大阪国際空港", "10:17", "10:29:井口堂", "10:41", "10:53",
            "11:05:ダイハツ本社前", "11:17", "11:29:井口堂", "11:41", "11:53",
            "12:05:大阪国際空港", "12:17", "12:29:井口堂", "12:41", "12:53",
            "13:05:ダイハツ本社前", "13:17", "13:29:井口堂", "13:41", "13:53",
            "14:05:大阪国際空港", "14:17", "14:29:井口堂", "14:41", "14:53",
            "15:05:ダイハツ本社前", "15:17", "15:29:井口堂", "15:40", "15:50",
            "16:00", "16:10", "16:20", "16:29", "16:30", "16:40", "16:50",
            "17:00:大阪国際空港", "17:10:ダイハツ本社前", "17:20", "17:30", "17:40", "17:50",
            "18:00:大阪国際空港", "18:10:ダイハツ本社前", "18:20", "18:30", "18:42", "18:54",
            "19:00:井口堂", "19:06", "19:18", "19:30", "19:42", "19:54",
            "20:06:井口堂", "20:18", "20:30", "20:42", "20:54:井口堂",
            "21:15", "21:20", "21:45",
            "22:06:井口堂", "22:20:井口堂"
        ]
    }
}

# ==========================================
# 2. フロントエンド（HTML/CSS/JS 完全版）
# ==========================================
HTML_CONTENT = """
<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>運行情報モニタ</title>
<style>
  body { background-color: #050505; color: #ffffff; font-family: 'Meiryo', sans-serif; margin: 0; padding: 10px; display: flex; flex-direction: column; min-height: 100vh; box-sizing: border-box; }
  
  .board { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; flex: 1; margin-bottom: 15px; }
  .column { border: 2px solid #333; display: flex; flex-direction: column; background-color: #111; border-radius: 8px; overflow: hidden; }
  
  .header { padding: 8px 10px; font-weight: bold; color: #000; text-align: center; }
  .header .line-title { font-size: 1.1rem; line-height: 1.2; }
  .header .station-title { font-size: 0.95rem; font-weight: normal; margin-top: 2px; }
  .umeda { background-color: #cce0ff; }
  .takarazuka { background-color: #ffd9b3; }
  .bus { background-color: #ccffcc; }

  .direction { text-align: center; font-size: 1.4rem; padding: 10px 0; border-bottom: 2px solid #555; background-color: #222; }
  .direction span { font-size: 0.9rem; color: #aaa; }
  
  /* 移動時間バッジ */
  .walk-badge { display: inline-block; background-color: #444; color: #ffd700; font-size: 0.8rem; font-weight: normal; padding: 2px 8px; border-radius: 10px; margin-top: 4px; border: 1px solid #666; }

  .row { padding: 15px; border-bottom: 1px solid #333; flex: 1; display: flex; flex-direction: column; justify-content: center; }
  .row:last-child { border-bottom: none; }
  .order-wrap { display: flex; align-items: center; justify-content: space-between; margin-bottom: 5px; }
  .order { font-size: 1rem; color: #aaa; }
  
  /* 終電・終バスタグ */
  .last-badge {
      background-color: #d90000;
      color: #fff;
      font-size: 0.85rem;
      font-weight: bold;
      padding: 2px 8px;
      border-radius: 4px;
      border: 1px solid #ff4d4d;
      animation: blinkRed 1.5s infinite;
  }
  @keyframes blinkRed {
      0%, 100% { opacity: 1; }
      50% { opacity: 0.4; }
  }

  .train-info { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
  
  /* 時刻ブロック（時2桁 : 分2桁） */
  .time-group { display: flex; align-items: center; gap: 2px; }
  .colon { font-size: 2.2rem; font-weight: bold; margin: 0 2px; color: #888; line-height: 1; }
  
  /* パタパタ風アニメーションのベースパネル */
  .flap-panel {
      position: relative;
      background-color: #1a1a1a;
      border: 1px solid #333;
      border-radius: 4px;
      box-shadow: inset 0 2px 4px rgba(255,255,255,0.1), 0 3px 5px rgba(0,0,0,0.8);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
      box-sizing: border-box;
  }
  
  /* 数字フラップ専用マス（時2マス、分2マス） */
  .digit-panel {
      width: 28px;
      height: 48px;
      font-size: 2.6rem;
      font-weight: bold;
      font-family: monospace;
      color: #fff;
  }
  
  /* 種別・行き先パネル */
  .type-panel {
      padding: 4px;
      min-width: 65px;
      min-height: 34px;
  }
  .dest-panel {
      width: 100%;
      min-height: 42px;
  }
  
  /* パタパタ特有の真ん中の黒い分割線 */
  .flap-panel::after {
      content: '';
      position: absolute;
      top: 50%;
      left: 0;
      right: 0;
      height: 2px;
      background-color: #000;
      z-index: 15;
      box-shadow: 0 1px 0 rgba(255,255,255,0.1);
  }
  
  /* 高速パタパタ回転 */
  @keyframes flapFast {
      0% { transform: perspective(300px) rotateX(0deg); }
      50% { transform: perspective(300px) rotateX(-90deg); }
      100% { transform: perspective(300px) rotateX(0deg); }
  }
  .flapping-anim > div {
      animation: flapFast 0.1s infinite linear;
      transform-origin: center;
  }

  /* 最後の1枚がパタンと落ちる */
  @keyframes flipDownFinal {
      0% { transform: perspective(300px) rotateX(-90deg); opacity: 0; }
      100% { transform: perspective(300px) rotateX(0deg); opacity: 1; }
  }
  .flap-finish > div {
      transform-origin: top;
      animation: flipDownFinal 0.25s ease-out forwards;
  }

  /* フォント・文字設定 */
  .flap-content { position: relative; z-index: 10; line-height: 1; text-align: center; }
  .destination { font-size: 1.8rem; font-weight: bold; letter-spacing: 2px; }
  .type-text { font-size: 1.2rem; font-weight: bold; padding: 2px 6px; border-radius: 2px; }
  
  .type-local { background-color: #000; color: #fff; border: 1px solid #fff; }
  .type-express { background-color: #ff7e00; color: #fff; border: 1px solid #ff7e00; }
  .type-semi { background-color: #228b22; color: #fff; border: 1px solid #228b22; }
  .type-commuter { background-color: #e65100; color: #fff; border: 1px solid #e65100; }
  .type-ltd { background-color: #cc0066; color: #fff; border: 1px solid #cc0066; }
  .type-route { background-color: #4CAF50; color: #fff; border: 1px solid #4CAF50; }
  .type-closed { background-color: #333; color: #777; border: 1px solid #444; }

  .ended-text { color: #888; letter-spacing: 4px; font-size: 1.5rem; font-weight: bold; }
  
  .ticker-wrap { width: 100%; background-color: #222; border: 2px solid #444; height: 50px; display: flex; align-items: center; overflow: hidden; position: relative; border-radius: 8px; flex-shrink: 0; }
  .ticker-title { background-color: #ff3333; color: white; padding: 0 15px; height: 100%; display: flex; align-items: center; font-weight: bold; font-size: 1.2rem; z-index: 10; position: absolute; left: 0; }
  .ticker-title.normal { background-color: #333; color: #aaa; }
  .ticker-move { display: inline-block; white-space: nowrap; padding-left: 100%; animation: ticker 20s linear infinite; font-size: 1.3rem; font-weight: bold; color: #ffcc00; }
  .ticker-move.normal { animation: none; padding-left: 150px; color: #aaa; font-weight: normal; }
  @keyframes ticker { 0% { transform: translate3d(0, 0, 0); } 100% { transform: translate3d(-100%, 0, 0); } }
  
  .footer-info { display: flex; justify-content: flex-end; align-items: center; gap: 15px; margin-top: 5px; font-size: 0.9rem; color: #777; }
  #dia-type { background-color: #555; padding: 3px 10px; border-radius: 12px; font-weight: bold; color: #fff; }
  
  @media (max-width: 1024px) { .board { grid-template-columns: repeat(2, 1fr); } }
  @media (max-width: 600px) {
    .board { grid-template-columns: 1fr; }
    .digit-panel { width: 24px; height: 42px; font-size: 2.2rem; }
    .destination { font-size: 1.5rem; }
    .ticker-title { font-size: 1rem; padding: 0 10px; }
    .ticker-move { font-size: 1.1rem; }
    .ticker-move.normal { padding-left: 100px; }
  }
</style>
</head>
<body>

<div class="board">
  <!-- 電車：池田駅 梅田方面 -->
  <div class="column" id="col-umeda">
    <div class="header umeda">
      <div class="line-title">阪急電鉄 宝塚線</div>
      <div class="station-title">池田駅 / Ikeda Sta.</div>
    </div>
    <div class="direction">大阪梅田方面<br><span>for Osaka-umeda</span><br><div class="walk-badge">🚶 徒歩15分考慮</div></div>
  </div>

  <!-- 電車：池田駅 宝塚方面 -->
  <div class="column" id="col-takarazuka">
    <div class="header takarazuka">
      <div class="line-title">阪急電鉄 宝塚線</div>
      <div class="station-title">池田駅 / Ikeda Sta.</div>
    </div>
    <div class="direction">宝塚方面<br><span>for Takarazuka</span><br><div class="walk-badge">🚶 徒歩15分考慮</div></div>
  </div>

  <!-- バス：五月山公園・大広寺 池田駅方面 -->
  <div class="column" id="col-bus-ikeda">
    <div class="header bus">
      <div class="line-title">阪急バス</div>
      <div class="station-title">五月山公園・大広寺（西向き）</div>
    </div>
    <div class="direction">池田駅 方面<br><span>for Ikeda Sta.</span><br><div class="walk-badge">🚶 徒歩5分考慮</div></div>
  </div>

  <!-- バス：五月山公園・大広寺 石橋・空港方面 -->
  <div class="column" id="col-bus-ishibashi">
    <div class="header bus">
      <div class="line-title">阪急バス</div>
      <div class="station-title">五月山公園・大広寺（東向き）</div>
    </div>
    <div class="direction">石橋・大阪空港 方面<br><span>for Ishibashi / Airport</span><br><div class="walk-badge">🚶 徒歩5分考慮</div></div>
  </div>
</div>

<div class="ticker-wrap" id="ticker-wrap">
  <div class="ticker-title normal" id="ticker-title">運行情報</div>
  <div class="ticker-move normal" id="ticker-text">平常運転</div>
</div>

<div class="footer-info">
    <div id="status">更新待機中...</div>
    <div id="dia-type">--ダイヤ</div>
</div>

<script>
const flapDestinations = [
    "大阪梅田", "宝塚", "豊中", "池田", "石橋阪大前", 
    "雲雀丘花屋敷", "川西能勢口", "日生中央", "箕面", "牧落", 
    "桜井", "蛍池", "清荒神", "売布神社", "中山観音", "山本", 
    "回送", "貸切", "臨時", "営業終了",
    "ダイハツ本社前", "大阪国際空港", "井口堂", "阪急池田駅", "阪急石橋北口"
];
const flapTypes = [
    {text: "普通", cls: "type-local"}, {text: "準急", cls: "type-semi"},
    {text: "急行", cls: "type-express"}, {text: "通勤急行", cls: "type-express"},
    {text: "通勤特急", cls: "type-commuter"}, {text: "特急", cls: "type-ltd"},
    {text: "直通特急", cls: "type-ltd"}, {text: "路線", cls: "type-route"},
    {text: "回送", cls: "type-local"}, {text: "終了", cls: "type-closed"}
];

function triggerFlap(element, mode, finalData, delayMs) {
    setTimeout(() => {
        let count = 0;
        const interval = 80; 
        const duration = 2800;
        const maxCount = Math.floor(duration / interval);
        
        let currentIndex = Math.floor(Math.random() * 20); 
        element.classList.add('flapping-anim');
        
        const timer = setInterval(() => {
            count++;
            if (count >= maxCount) {
                clearInterval(timer);
                element.classList.remove('flapping-anim');
                element.classList.add('flap-finish');
                
                if (mode === 'digit') {
                    element.innerHTML = `<div class="flap-content">${finalData}</div>`;
                } else if (mode === 'type') {
                    element.innerHTML = `<div class="flap-content type-text ${finalData.cls}">${finalData.text}</div>`;
                } else if (mode === 'dest') {
                    const extraCls = finalData === "営業終了" ? "ended-text" : "";
                    element.innerHTML = `<div class="flap-content destination ${extraCls}">${finalData}</div>`;
                }
                setTimeout(() => element.classList.remove('flap-finish'), 300);
            } else {
                if (mode === 'digit') {
                    element.innerHTML = `<div class="flap-content">${Math.floor(Math.random() * 10)}</div>`;
                } else if (mode === 'type') {
                    currentIndex = (currentIndex + 1) % flapTypes.length;
                    const d = flapTypes[currentIndex];
                    element.innerHTML = `<div class="flap-content type-text ${d.cls}">${d.text}</div>`;
                } else if (mode === 'dest') {
                    currentIndex = (currentIndex + 1) % flapDestinations.length;
                    const d = flapDestinations[currentIndex];
                    element.innerHTML = `<div class="flap-content destination">${d}</div>`;
                }
            }
        }, interval);
    }, delayMs);
}

const isColumnBuilt = { umeda: false, takarazuka: false, bus_ikeda: false, bus_ishibashi: false };
const prevRowData = {
    umeda: [null, null],
    takarazuka: [null, null],
    bus_ikeda: [null, null],
    bus_ishibashi: [null, null]
};

function buildColumnSkeleton(colId) {
    const column = document.getElementById(colId);
    column.querySelectorAll('.row').forEach(r => r.remove());
    
    for (let i = 0; i < 2; i++) {
        const orderText = i === 0 ? "先発 1st" : "次発 2nd";
        const row = document.createElement('div');
        row.className = 'row';
        row.id = `${colId}-row-${i}`;
        row.innerHTML = `
            <div class="order-wrap">
                <div class="order">${orderText}</div>
                <div class="badge-slot"></div>
            </div>
            <div class="train-info">
                <div class="time-group">
                    <div class="flap-panel digit-panel" data-slot="h1"><div class="flap-content">-</div></div>
                    <div class="flap-panel digit-panel" data-slot="h2"><div class="flap-content">-</div></div>
                    <div class="colon">:</div>
                    <div class="flap-panel digit-panel" data-slot="m1"><div class="flap-content">-</div></div>
                    <div class="flap-panel digit-panel" data-slot="m2"><div class="flap-content">-</div></div>
                </div>
                <div class="flap-panel type-panel" data-slot="type"><div class="flap-content type-text type-local">-</div></div>
            </div>
            <div class="flap-panel dest-panel" data-slot="dest"><div class="flap-content destination">-</div></div>
        `;
        column.appendChild(row);
    }
}

async function fetchTransitData() {
    try {
        const response = await fetch('/api/transit');
        const data = await response.json();
        
        document.getElementById('dia-type').innerText = data.is_weekend ? "土休日ダイヤ" : "平日ダイヤ";
        document.getElementById('dia-type').style.backgroundColor = data.is_weekend ? "#d9534f" : "#5bc0de";

        const updateColumn = (colId, dataArray, key) => {
            const column = document.getElementById(colId);

            if (!isColumnBuilt[key]) {
                buildColumnSkeleton(colId);
                isColumnBuilt[key] = true;
            }

            const displayRows = [
                dataArray[0] || { time: "--:--", dest: "営業終了", type: "--", is_closed: true, is_last: false },
                dataArray[1] || { time: "--:--", dest: "営業終了", type: "--", is_closed: true, is_last: false }
            ];

            const firstChanged = JSON.stringify(displayRows[0]) !== JSON.stringify(prevRowData[key][0]);

            displayRows.forEach((info, index) => {
                const curStr = JSON.stringify(info);
                const prevStr = JSON.stringify(prevRowData[key][index]);

                if (curStr !== prevStr) {
                    const rowElem = document.getElementById(`${colId}-row-${index}`);
                    if (!rowElem) return;

                    const badgeSlot = rowElem.querySelector('.badge-slot');
                    const slotH1 = rowElem.querySelector('[data-slot="h1"]');
                    const slotH2 = rowElem.querySelector('[data-slot="h2"]');
                    const slotM1 = rowElem.querySelector('[data-slot="m1"]');
                    const slotM2 = rowElem.querySelector('[data-slot="m2"]');
                    const slotType = rowElem.querySelector('[data-slot="type"]');
                    const slotDest = rowElem.querySelector('[data-slot="dest"]');

                    const rowBaseDelay = (index === 1 && firstChanged) ? 3200 : 0;

                    if (info.is_closed) {
                        badgeSlot.innerHTML = "";
                        triggerFlap(slotH1, 'digit', '-', rowBaseDelay);
                        triggerFlap(slotH2, 'digit', '-', rowBaseDelay + 100);
                        triggerFlap(slotM1, 'digit', '-', rowBaseDelay + 200);
                        triggerFlap(slotM2, 'digit', '-', rowBaseDelay + 300);
                        triggerFlap(slotType, 'type', { text: "終了", cls: "type-closed" }, rowBaseDelay + 450);
                        triggerFlap(slotDest, 'dest', "営業終了", rowBaseDelay + 600);
                    } else {
                        if (info.is_last) {
                            const badgeText = key.startsWith('bus') ? "終バス" : "終電";
                            badgeSlot.innerHTML = `<span class="last-badge">${badgeText}</span>`;
                        } else {
                            badgeSlot.innerHTML = "";
                        }

                        const [hh, mm] = info.time.split(":");
                        const h1 = hh[0], h2 = hh[1];
                        const m1 = mm[0], m2 = mm[1];
                        
                        let typeClass = "type-local";
                        if (info.type.includes("急行")) typeClass = "type-express";
                        else if (info.type.includes("準急")) typeClass = "type-semi";
                        else if (info.type.includes("通勤特急")) typeClass = "type-commuter";
                        else if (info.type.includes("特急") || info.type.includes("直通特急")) typeClass = "type-ltd";
                        else if (info.type === "路線") typeClass = "type-route";

                        triggerFlap(slotH1, 'digit', h1, rowBaseDelay);
                        triggerFlap(slotH2, 'digit', h2, rowBaseDelay + 100);
                        triggerFlap(slotM1, 'digit', m1, rowBaseDelay + 200);
                        triggerFlap(slotM2, 'digit', m2, rowBaseDelay + 300);
                        triggerFlap(slotType, 'type', { text: info.type, cls: typeClass }, rowBaseDelay + 450);
                        triggerFlap(slotDest, 'dest', info.dest, rowBaseDelay + 600);
                    }

                    prevRowData[key][index] = info;
                }
            });
        };

        updateColumn('col-umeda', data.umeda, 'umeda');
        updateColumn('col-takarazuka', data.takarazuka, 'takarazuka');
        updateColumn('col-bus-ikeda', data.bus_ikeda, 'bus_ikeda');
        updateColumn('col-bus-ishibashi', data.bus_ishibashi, 'bus_ishibashi');
        
        const tickerTitle = document.getElementById('ticker-title');
        const tickerText = document.getElementById('ticker-text');
        if (data.status_info !== "平常運転") {
            tickerTitle.className = "ticker-title";
            tickerText.className = "ticker-move";
            tickerText.innerText = data.status_info;
        } else {
            tickerTitle.className = "ticker-title normal";
            tickerText.className = "ticker-move normal";
            tickerText.innerText = "現在、遅延等の情報はありません。";
        }
        
        document.getElementById('status').innerText = `最終更新: ${data.updated_at}`;
    } catch (error) {
        console.error(error);
    }
}

fetchTransitData();
setInterval(fetchTransitData, 10000);
</script>
</body>
</html>
"""

# ==========================================
# 3. バックエンド処理（多重化ステータス監視対応）
# ==========================================
def get_logical_date():
    now = datetime.now(JST)
    if now.hour < 4:
        return now - timedelta(days=1)
    return now

def is_weekend_or_holiday(dt):
    if dt.weekday() >= 5:
        return True
    if jpholiday.is_holiday(dt.date()):
        return True
    return False

def get_today_timetable(timetable_dict):
    logical_date = get_logical_date()
    if is_weekend_or_holiday(logical_date):
        return timetable_dict["weekend"]
    else:
        return timetable_dict["weekday"]

def get_next_two_departures(timetable_list, default_dest, default_kind, offset_minutes=0):
    now = datetime.now(JST)
    target_minutes = now.hour * 60 + now.minute + offset_minutes
    
    if now.hour < 4:
        target_minutes += 24 * 60

    total_count = len(timetable_list)
    future_times = []
    
    for idx, t_data in enumerate(timetable_list):
        parts = t_data.split(":")
        h_str = parts[0]
        m_str = parts[1]
        
        dest = parts[2] if len(parts) >= 3 and parts[2] != "" else default_dest
        kind = parts[3] if len(parts) >= 4 and parts[3] != "" else default_kind
            
        h, m = int(h_str), int(m_str)
        t_minutes = h * 60 + m
        
        if h < 4:
            t_minutes += 24 * 60
            
        if t_minutes > target_minutes:
            is_last = (idx == total_count - 1)
            future_times.append({
                "time": f"{h_str}:{m_str}",
                "dest": dest,
                "type": kind,
                "is_last": is_last,
                "is_closed": False
            })
            
    return future_times[:2]

def get_railway_status():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }
    
    # 1. プライマリ：Yahoo!路線情報
    try:
        url_yahoo = "https://transit.yahoo.co.jp/diainfo/284/0"
        res_y = requests.get(url_yahoo, headers=headers, timeout=4)
        if res_y.status_code == 200:
            soup_y = BeautifulSoup(res_y.text, "html.parser")
            status_box = soup_y.find("div", id="mdServiceStatus")
            if status_box:
                dt = status_box.find("dt")
                dd = status_box.find("dd")
                title = dt.get_text(strip=True) if dt else ""
                detail = dd.get_text(strip=True) if dd else ""
                if title and "平常" not in title:
                    return f"【阪急宝塚線】{title}：{detail}" if detail else f"【阪急宝塚線】{title}"
    except Exception as e:
        print(f"Yahoo運行情報取得失敗: {e}")

    # 2. バックアップ：阪急電鉄 公式運行情報
    try:
        url_hankyu = "https://www.hankyu.co.jp/railinfo/index.html"
        res_h = requests.get(url_hankyu, headers=headers, timeout=4)
        if res_h.status_code == 200:
            soup_h = BeautifulSoup(res_h.text, "html.parser")
            page_text = soup_h.get_text()
            if "宝塚線" in page_text:
                trouble_elems = soup_h.find_all(["div", "p", "li"], class_=lambda c: c and any(k in c for k in ["trouble", "info", "status", "message"]))
                for elem in trouble_elems:
                    text = elem.get_text(strip=True)
                    if "宝塚線" in text and any(w in text for w in ["遅れ", "見合わせ", "運休", "事故"]):
                        return f"【公式情報】{text}"
    except Exception as e:
        print(f"阪急公式運行情報取得失敗: {e}")

    return "平常運転"

@app.get("/api/transit")
def read_transit_info():
    logical_date = get_logical_date()
    is_weekend = is_weekend_or_holiday(logical_date)
    
    return {
        "umeda": get_next_two_departures(get_today_timetable(TIMETABLE["umeda"]), "大阪梅田", "普通", WALK_TIME_STATION),
        "takarazuka": get_next_two_departures(get_today_timetable(TIMETABLE["takarazuka"]), "宝塚", "普通", WALK_TIME_STATION),
        "bus_ikeda": get_next_two_departures(get_today_timetable(TIMETABLE["bus_ikeda"]), "阪急池田駅", "路線", WALK_TIME_BUS),
        "bus_ishibashi": get_next_two_departures(get_today_timetable(TIMETABLE["bus_ishibashi"]), "阪急石橋北口", "路線", WALK_TIME_BUS),
        "is_weekend": is_weekend,
        "status_info": get_railway_status(),
        "updated_at": datetime.now(JST).strftime('%H:%M:%S')
    }

@app.get("/")
def read_root():
    return HTMLResponse(content=HTML_CONTENT)
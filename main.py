# hello person reading this here is my explanation of the setup
# you will need some packages in your pip, so either do pip install -r requirements.txt or run this command
# pip install python-osc spotipy python-dotenv commentjson keyboard requests GPUtil psutil PyYAML speedtest-cli lrclibapi pylrc


# you will need to set up spotify for developers and open up the developer dashboard
# im not gonna tell you how to set it up so google it (or if you know me as a friend, u can dm me dw)
# then create an app, name it whatever, app description whatever, make the redirect URI https://example.com/, and toggle Web API and Web Playback SDK
# then from the app grab the client id and generate a client secret, make a .env file, and set it up like this
# CLIENT_ID=[client id here]
# CLIENT_SECRET=[client secret here]
# then whenever you run the program. it will open something in your web brower, just listen to the instructions from the console
# it will likely tell you to paste where you were redirected, so do that

# then, i recommend for lrclib to make an application with it
# just go onto lrclib.net/developers, make an account, and make an application
# then in your .env set LRCLIB_APPLICATION_ID=[application id]

# if any other errors pop up tell me and i will take a look !!!!!!!
# also if you want anything else easily configurable lmk i can edit my code

# also if youre wondeirng about inconsistent commenting i just place them randomly when i feel like it (rarely) so

from pythonosc.udp_client import SimpleUDPClient
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import ThreadingOSCUDPServer
from tinyoscquery.queryservice import OSCQueryService
from tinyoscquery.utility import get_open_tcp_port, get_open_udp_port
import time
import spotipy
from spotipy.oauth2 import SpotifyOAuth
import os
from dotenv import load_dotenv
import json
import commentjson
import keyboard
from datetime import datetime, timedelta
import socket
import threading
import math
import requests
from spotipy.exceptions import SpotifyException
import subprocess
import re
import GPUtil
import psutil
import json
import sys
import yaml
import speedtest
from lrclib import LrcLibAPI
import pylrc
from pylrc.classes import Lyrics, LyricLine
import bisect
from urllib.parse import quote_plus
import syncedlyrics
from collections.abc import Callable
import pykakasi
from functools import lru_cache

load_dotenv()

CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")
LRCLIB_APPLICATION_ID = os.getenv("LRCLIB_APPLICATION_ID")
REDIRECT_URI = "https://example.com/"

scopes = ["user-read-currently-playing", "user-read-playback-state"]

sp = spotipy.Spotify(
    auth_manager=SpotifyOAuth(
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        redirect_uri=REDIRECT_URI,
        scope=scopes,
    ),
    retries=0,
    status_retries=0,
    requests_timeout=10,
)


def debug(*args, **kwargs):
    print("DEBUG:", *args, **kwargs)


CONFIG_PATH = "config.yaml"
config = None
with open(CONFIG_PATH, "r", encoding="utf-8") as file:
    config = yaml.safe_load(file)
print("CONFIG: \n" + yaml.safe_dump(config, stream=None, allow_unicode=True, indent=4))


japanese_pattern = re.compile(r"[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF]")


def has_japanese(text):
    return bool(japanese_pattern.search(text))


kks = pykakasi.kakasi()


# replace all instances of {someTextWITHvaryingCAPITALIZATION} with {sometextwithvaryingcapitalization}
def sanitize_template(template: str):
    return re.sub(
        r"\{([a-zA-Z]+)\}",
        lambda match: f"{{{match.group(1).lower()}}}",
        template,
    )


def make_methods_static(cls):
    for name, value in list(vars(cls).items()):
        if name.startswith("__") and name.endswith("__"):
            continue
        if isinstance(value, (staticmethod, classmethod)):
            continue
        if callable(value):
            setattr(cls, name, staticmethod(value))
    return cls


@make_methods_static
# prioritizes top functions
class LyricProviders:
    def get_lrcred_lyrics(track):
        if track.get("item", None):
            item = track["item"]
            uri = item["uri"]
            if "local" in uri.split(":")[1]:
                return None
            track_info = sp.track(uri)
            isrc = track_info.get("external_ids", {}).get("isrc")
            if isrc:
                headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
                response = requests.get(
                    f"https://lrc.red/s/{isrc}.lrc", headers=headers
                )

                if response.status_code == 404:
                    return None
                else:
                    return response.text

        return None

    def get_lrclib_lyrics(track):
        if track.get("item", None):
            item = track["item"]
            name = item["name"]
            artist = item["artists"][0]["name"]
            album = item["album"]["name"]
            duration = item["duration_ms"] // 1000

            try:
                lyrics = lrclib.get_lyrics(name, artist, album, duration)
                return lyrics.synced_lyrics or None
            except Exception as e:
                basic_error = str(e)
                if "404 Not Found" in basic_error:
                    return None

        return None

    def get_megalobiz_lyrics(track):
        if track.get("item", None):
            item = track["item"]
            name = item["name"]
            artist = item["artists"][0]["name"]
            return syncedlyrics.search(
                f"{name} {artist}",
                synced_only=True,
                providers=["megalobiz"],
            )

        return None

    def get_lrcmux_lyrics(track):
        if track.get("item", None):
            item = track["item"]
            uri = item["uri"]
            name = quote_plus(item["name"])
            artist = quote_plus(item["artists"][0]["name"])
            album = quote_plus(item["album"]["name"])
            duration = item["duration_ms"] // 1000
            isrc = None
            if "local" not in uri.split(":")[1]:
                track_info = sp.track(uri)
                isrc = track_info.get("external_ids", {}).get("isrc")
            # WOWIE ZOWIE THAT IS A LONG LINK
            link = f"https://api.lrcmux.dev/get?artist={artist}&title={name}&album={album}&duration={duration}&level=line&format=lrc&fetch=default&strict=true"
            if isrc:
                link += f"&isrc={quote_plus(isrc)}"

            headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
            response = requests.get(link, headers=headers)
            if response.ok:
                return response.text
            else:
                return None

        return None


lyric_providers: list[Callable[[dict], str]] = [
    value
    for name, value in list(vars(LyricProviders).items())
    if not name.startswith("__") and callable(value)
]
lyric_is_ready = threading.Event()
track_to_get_lyrics_from = None
current_lyrics: Lyrics | None = None


def delete_word_sync(text):
    return re.sub(r"<[^<>:]*(?::[^<>:]*)+>", "", text)


def fetch_lyrics_loop():
    global lyric_is_ready, track_to_get_lyrics_from, current_lyrics

    def reset_vars():
        global lyric_is_ready, track_to_get_lyrics_from
        lyric_is_ready.clear()
        track_to_get_lyrics_from = None

    while True:
        lyric_is_ready.wait()

        if track_to_get_lyrics_from is None:
            reset_vars()
            continue

        track = track_to_get_lyrics_from
        if not track.get("item"):
            reset_vars()
            continue

        lyrics = None
        for provider in lyric_providers:
            debug(f"polling {provider.__name__}")
            # WALRUS OPERATOR YAYYYYYYYY!!!!!!
            if lyrics := provider(track):
                syncedTimestamp = r"\[([0-9:.]+)\]"
                lines = lyrics.splitlines()
                isSynced = re.match(syncedTimestamp, lines[0]) is not None
                if isSynced:
                    break

        if not lyrics:
            reset_vars()
            continue

        current_lyrics = pylrc.parse(lyrics)
        for lyric in current_lyrics:
            lyric.text = delete_word_sync(lyric.text)

        if ROMAJIFY_LYRICS:
            for lyric in current_lyrics:
                if has_japanese(lyric.text):
                    converted = kks.convert(lyric.text)
                    constructed = " ".join(
                        part["hepburn"].strip() for part in converted
                    )
                    lyric.text = constructed
        reset_vars()


# if you get a KeyError with one of these then fix the json (one of these meaning config["SOME_SHIT"])
try:
    SILLY_MESSAGES = config["MESSAGES"]
    PROGRESS_FILLED_CHAR = config["PROGRESS_FILLED_CHARACTER"]
    PROGRESS_EMPTY_CHAR = config["PROGRESS_EMPTY_CHARACTER"]
    # ACTIVE_INFOS = config["ACTIVE_INFOS"]
    INVISIBLE_BACKGROUND = config["INVISIBLE_BACKGROUND"]
    SONG_BRACKETS = config["SONG_BRACKETS"]
    LITTLE_ICON_IN_SONG_NAME = config["LITTLE_ICON_IN_SONG_NAME"]
    ORIGINAL_WEATHER_TEMPLATE = config["WEATHER_TEMPLATE"]
    WEATHER_TEMPLATE = sanitize_template(ORIGINAL_WEATHER_TEMPLATE)
    WEATHER_UPDATE_INTERVAL = config["UPDATE_WEATHER_EVERY"]
    INTERNET_SPEED_INTERVAL = config["UPDATE_DOWNLOAD_UPLOAD_SPEED_EVERY"]
    USE_PROGRESS_BAR = config["USE_PROGRESS_BAR"]
    ROMAJIFY_LYRICS = config["ROMAJIFY_LYRICS"]
    USER_AGENT = config["USER_AGENT"]
    ITERATIONS_FOR_PAGE_CHANGE = config["ITERATIONS_FOR_PAGE_CHANGE"]
    TEMPLATES = config["TEMPLATES"]
    AFK_MESSAGE = config["AFK_MESSAGE"]
    COUNTDOWN_DATE = config["COUNTDOWN_DATE"]

except KeyError:
    print("config is fucked up. fix it :3")
    sys.exit("Fix the config.")

ALL_TEMPLATES = "".join(TEMPLATES)

MESSAGES_ACTIVE = r"{messages}" in ALL_TEMPLATES
SPOTIFY_ACTIVE = r"{spotify}" in ALL_TEMPLATES
TIME_ACTIVE = r"{time}" in ALL_TEMPLATES
BATTERY_ACTIVE = r"{battery}" in ALL_TEMPLATES
CPU_ACTIVE = r"{cpu}" in ALL_TEMPLATES
GPU_ACTIVE = r"{gpu}" in ALL_TEMPLATES
MEMORY_ACTIVE = r"{memory}" in ALL_TEMPLATES
WEATHER_ACTIVE = r"{weather}" in ALL_TEMPLATES
DOWNLOAD_SPEED_ACTIVE = r"{download}" in ALL_TEMPLATES
UPLOAD_SPEED_ACTIVE = r"{upload}" in ALL_TEMPLATES
LYRICS_ACTIVE = r"{lyrics}" in ALL_TEMPLATES


# not really sure we need a cache but might as well
@lru_cache
def info_active(info: str):
    return rf"{{{info.lower().strip()}}}" in ALL_TEMPLATES


def any_info_active(_infos: list | tuple):
    return any(info_active(info) for info in _infos)


localhost = "127.0.0.1"
vrchat_sending_port = 9000
sending_client = SimpleUDPClient(localhost, vrchat_sending_port)


SET_HEADPHONES = True


def on_spotify_toggle(address, state):
    print("spotify toggle:", state)
    global SET_HEADPHONES
    SET_HEADPHONES = state


IS_AFK = False


def on_afk(address, *args):
    global IS_AFK
    IS_AFK = args[0]
    print(args[0])


server_thread = None
oscqs = None


def setup_udp_shit():
    global server_thread, oscqs

    osc_port = get_open_udp_port()
    http_port = get_open_tcp_port()

    dispatcher = Dispatcher()
    dispatcher.map("/avatar/parameters/AFK", on_afk)
    dispatcher.map("/avatar/parameters/HeadphonesSpotifyToggle", on_spotify_toggle)

    server = ThreadingOSCUDPServer(("127.0.0.1", osc_port), dispatcher)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    oscqs = OSCQueryService("Cool-Awesome-Amazing-Chatbox", http_port, osc_port)

    debug(f"listening on udp {osc_port}, oscquery http on {http_port}")


setup_udp_shit()

lrclib = LrcLibAPI(USER_AGENT)
if LRCLIB_APPLICATION_ID:
    lrclib.session.headers.update(
        {
            "Lrclib-App-Id": LRCLIB_APPLICATION_ID,
        }
    )


def set_chatbox(message: str, hide_keyboard: bool = True, notify: bool = False):
    global DEBUG
    if DEBUG:
        debug(f"setting chatbox to:\n{message}")
    sending_client.send_message("/chatbox/input", [message, hide_keyboard, notify])


def set_avatar_parameter(parameter: str, value: int | float | bool | str):
    global DEBUG
    if DEBUG:
        debug(f"setting /avatar/parameters/{parameter} to: {value}")
    sending_client.send_message(f"/avatar/parameters/{parameter}", value)


# mm:ss or hh:mm:ss if more than an hour
def format_ms(ms: float):
    seconds = ms / 1000
    hours, remainder = divmod(int(seconds), 3600)
    minutes, seconds = divmod(remainder, 60)

    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    else:
        return f"{minutes:02d}:{seconds:02d}"


ITERATIONS_PER_SCROLL = 6
MAX_SONG_CHARS = config["MAX_SONG_CHARS"]


BREAK_CHARS = " -"


def split_pages(text: str, max_chars: int):
    pages = []
    text = text.lstrip(" ")

    while len(text) > max_chars:
        cut = max_chars

        if text[cut] not in BREAK_CHARS:
            last_break = max(text.rfind(char, 0, max_chars) for char in BREAK_CHARS)
            if last_break >= max_chars / 2:
                cut = last_break
                if text[cut] == "-":
                    cut += 1

        pages.append(text[:cut].rstrip())
        text = text[cut:].lstrip(" ")

    if text:
        pages.append(text)

    return pages


def scroll_text(
    text, iterator: int, max_chars=MAX_SONG_CHARS, hold_for=ITERATIONS_PER_SCROLL
):
    if len(text) <= max_chars:
        return text

    pages = split_pages(text, max_chars)
    page = (iterator // hold_for) % len(pages)
    result = pages[page].strip()

    if page > 0:
        result = "..." + result
    if page < len(pages) - 1:
        result += "..."

    return result


def format_song(current_track, iterator: int = 0, max_chars=MAX_SONG_CHARS):
    if current_track is not None and current_track.get("is_playing"):
        track_item = current_track["item"]

        song_name = scroll_text(track_item["name"], iterator, max_chars)
        first_artist = track_item["artists"][0]["name"]

        return f"{LITTLE_ICON_IN_SONG_NAME} {song_name} - {first_artist} {LITTLE_ICON_IN_SONG_NAME}"
    return ""


def generate_song_placeholder(current_track):
    if current_track is not None and current_track.get("is_playing"):
        track_item = current_track["item"]

        # song_name = scroll_text(track_item["name"], iterator, MAX_SONG_CHARS)
        first_artist = track_item["artists"][0]["name"]

        return f"{LITTLE_ICON_IN_SONG_NAME} [NAME_PLACEHOLDER] - {first_artist} {LITTLE_ICON_IN_SONG_NAME}"
    return ""


def format_progress_bar(percent_elapsed: float) -> str:
    filled_length = int(round(BAR_LENGTH * percent_elapsed))
    bar = PROGRESS_FILLED_CHAR * filled_length + PROGRESS_EMPTY_CHAR * (
        BAR_LENGTH - filled_length
    )
    return bar


def toggle_chatbox():
    global chatbox_is_shown
    chatbox_is_shown = not chatbox_is_shown
    print(f"chatbox {'on' if chatbox_is_shown else 'off'}!")


current_quest_battery = 69


def get_quest_battery():
    global current_quest_battery
    return current_quest_battery


def fetch_quest_battery():
    try:
        result = subprocess.run(
            ["adb", "shell", "dumpsys", "battery"],
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )

        match = re.search(r"level:\s*(\d+)", result.stdout)
        if match:
            return int(match.group(1))
    except (KeyboardInterrupt, SystemExit):
        raise
    except Exception as e:
        return e
    return None


def quest_battery_polling_loop():
    global current_quest_battery
    battery_level = fetch_quest_battery()
    if battery_level is None:
        debug("failed to get quest battery level!!!!!!! ahhhhhhh!!!!!!!")
    elif isinstance(battery_level, Exception):
        debug(f"failed to get quest battery level with exception {battery_level}")
    else:
        current_quest_battery = battery_level


current_cpu_usage = None


def get_gpu_usage():
    main_gpu: GPUtil.GPU = GPUtil.getGPUs()[0]
    return int(main_gpu.load * 100)


def cpu_usage_polling_loop():
    global current_cpu_usage
    while True:
        # FAKU PSUTIL YOU SUCK!!!!!!!
        cpu_usage_list = psutil.cpu_percent(interval=1, percpu=True)
        current_cpu_usage = max(cpu_usage_list)


def get_cpu_usage():
    return current_cpu_usage


def get_memory_usage_string():
    memory = psutil.virtual_memory()
    gigabyte = 1024**3
    used_memory = round(memory.used / gigabyte, 1)
    total_memory = round(memory.total / gigabyte, 1)
    return f"{used_memory}GB / {total_memory}GB"


def fetch_weather():
    try:
        wttr_response = requests.get("http://wttr.in/?format=j1", timeout=5)
        wttr_response.raise_for_status()
        weather_data = json.loads(wttr_response.text)

        current = weather_data["current_condition"][0]
        temp = current["temp_F"]
        feels_like = current["FeelsLikeF"]
        humidity = current["humidity"]
        description = current["weatherDesc"][0]["value"].rstrip()
        description_lowercase = description.lower()
        wind_speed = current["windspeedMiles"]

        return dict(
            current=current,
            temp=temp,
            feels_like=feels_like,
            humidity=humidity,
            description=description,
            description_lowercase=description_lowercase,
            wind_speed=wind_speed,
        )

    except requests.exceptions.RequestException as e:
        print(f"failed to get weather: {e}")


# okay if youre looking at this code and youre thinking "okay this function is literally fucking useless" i like having all of them
# be like get_blah_blah() so even if its literally useless to be putting this in a function i think its FINE SO FUCK YOU
def get_current_weather():
    global current_weather
    return current_weather


def weather_polling_loop():
    global current_weather
    while True:
        current_weather = fetch_weather()
        minutes_to_seconds = 60
        time.sleep(WEATHER_UPDATE_INTERVAL * minutes_to_seconds)


def get_download_speed():
    global download_speed_megabits
    return download_speed_megabits


def get_upload_speed():
    global upload_speed_megabits
    return upload_speed_megabits


def internet_speed_polling_loop():
    global download_speed_megabits, upload_speed_megabits
    st = speedtest.Speedtest()
    st.get_best_server()
    while True:
        download_bps = st.download()
        upload_bps = st.upload()
        bits_to_megabits = 1000000
        download_speed_megabits = download_bps / bits_to_megabits
        upload_speed_megabits = upload_bps / bits_to_megabits
        minutes_to_seconds = 60
        time.sleep(INTERNET_SPEED_INTERVAL * minutes_to_seconds)


def get_timedelta_parts(td: timedelta):
    HOUR = 3600
    MINUTE = 60
    days = td.days
    hours, remainder = divmod(td.seconds, HOUR)
    minutes, seconds = divmod(remainder, MINUTE)
    time_dict = {}
    time_dict["days"] = days
    time_dict["hours"] = hours
    time_dict["minutes"] = minutes
    time_dict["seconds"] = seconds
    return time_dict


def get_uptime():
    return time.time() - psutil.boot_time()


def get_uptime_parts():
    uptime = get_uptime()
    td = timedelta(seconds=uptime)
    return get_timedelta_parts(td)


def parse_date(date: str):
    date = " ".join(date.split())

    formats = [
        # 24-hour formats
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y %H:%M",
        # 12-hour formats (with seconds)
        "%m/%d/%Y %I:%M:%S %p",
        "%m/%d/%Y %I:%M:%S%p",
        # 12-hour formats (without seconds)
        "%m/%d/%Y %I:%M %p",
        "%m/%d/%Y %I:%M%p",
    ]

    for format in formats:
        try:
            return datetime.strptime(date, format)
        except ValueError:
            continue

    raise ValueError(f"config date format does not match any expected format: {date}")


parse_date(
    COUNTDOWN_DATE
)  # if this fails then the date format is wrong, just an early exit

current_weather = {}
download_speed_megabits = None
upload_speed_megabits = None

chatbox_is_shown = True

# this hotkey adds an easy way for external programs to toggle the chatbox, not technically necessary but i have my own
# gui program that i use it in lol
keyboard.add_hotkey("ctrl+shift+;", toggle_chatbox)

BAR_LENGTH = config["BAR_LENGTH"]
DEBUG = config["DEBUG"]
ITERATIONS_FOR_MESSAGE_CHANGE = config["ITERATIONS_FOR_MESSAGE_CHANGE"]

SPOTIFY_POLL_INTERVAL = 5
RATE_LIMIT_RETRY = 3


def start_polling_loop(target):
    return threading.Thread(target=target, daemon=True).start()


def start_polling_loops(*targets):
    return [start_polling_loop(target) for target in targets]


if __name__ == "__main__":
    iterator = 0
    current_silly_message_index = 0

    track = None
    last_poll = 0.0
    poll_stamp = 0.0
    rate_limited = False
    last_chatbox = ""
    current_track_uri = ""

    threads = start_polling_loops(
        cpu_usage_polling_loop,
        weather_polling_loop,
        internet_speed_polling_loop,
        fetch_lyrics_loop,
    )

    print("chatbox started!")

    while True:

        now = time.monotonic()
        wait_time = RATE_LIMIT_RETRY if rate_limited else SPOTIFY_POLL_INTERVAL
        infos = {}

        if now - last_poll >= wait_time and chatbox_is_shown and SPOTIFY_ACTIVE:
            last_poll = now
            try:
                track = sp.currently_playing()

                if DEBUG:
                    debug("polling spotify")
                playing = bool(
                    track is not None
                    and track.get("is_playing")
                    and track.get("item") is not None
                )
                if SET_HEADPHONES:
                    set_avatar_parameter("Headphones", playing)
                poll_stamp = now
                rate_limited = False
            except SpotifyException as e:
                if e.http_status == 429:
                    rate_limited = True
                    track = None
                    print("rate limited")
                else:
                    print(f"spotify error: {e}")
            except requests.exceptions.RequestException as e:
                print(f"network error: {e}")
            except KeyboardInterrupt:
                raise
            except Exception as e:
                print(f"currently playing error: {e}")

        chatbox = ""
        if info_active("messages"):
            infos["messages"] = SILLY_MESSAGES[current_silly_message_index]

        playing = (
            track is not None
            and track.get("is_playing")
            and track.get("item") is not None
        )
        if info_active("spotify"):
            if playing:
                track_item = track["item"]
                total_ms = track_item["duration_ms"]
                elapsed_ms = track["progress_ms"] + (now - poll_stamp) * 1000
                elapsed_ms = min(elapsed_ms, total_ms)
                percent = elapsed_ms / total_ms if total_ms else 0

                track_uri = track_item["uri"]
                if current_track_uri != track_uri:
                    current_track_uri = track_uri
                    debug(f"New song: {track_item["name"]}")
                    if info_active("lyrics"):
                        current_lyrics = None
                        track_to_get_lyrics_from = track
                        lyric_is_ready.set()

                spotify_string = ""
                spotify_string += format_song(track, iterator) + "\n"
                # this was made before i made it used templated so its a little more hardcoded

                # infos["song_elapsed"] = format_ms(elapsed_ms)
                # infos["song_length"] = format_ms(total_ms)
                # infos["progress_bar"] = (
                #     f"{SONG_BRACKETS["OPEN"]}{format_ms(elapsed_ms)} {format_progress_bar(percent)} {format_ms(total_ms)}{SONG_BRACKETS["CLOSED"]}"
                # )
                # infos["progress_bar"] = format_progress_bar(percent)
                if USE_PROGRESS_BAR:
                    spotify_string += f"{SONG_BRACKETS["OPEN"]}{format_ms(elapsed_ms)} {format_progress_bar(percent)} {format_ms(total_ms)}{SONG_BRACKETS["CLOSED"]}"
                else:
                    spotify_string += f"{SONG_BRACKETS["OPEN"]}{format_ms(elapsed_ms)}/{format_ms(total_ms)}{SONG_BRACKETS["CLOSED"]}"

                infos["spotify"] = spotify_string

            else:
                spotify_string = ""
                spotify_string += "Spotify is Paused"
                infos["spotify"] = spotify_string

        if info_active("time"):
            # chatbox +=
            infos["time"] = datetime.now().strftime("%I:%M %p")

        if info_active("battery"):
            battery_level = get_quest_battery()
            if battery_level is not None:
                infos["battery"] = f"🔋{battery_level}%"

        if info_active("cpu"):
            cpu_usage = get_cpu_usage()
            infos["cpu"] = (
                f"CPU: {'Loading...' if cpu_usage is None else str(cpu_usage) + "%"}"
            )

        if info_active("gpu"):
            gpu_usage = get_gpu_usage()
            infos["gpu"] = f"GPU: {gpu_usage}%"

        if info_active("memory"):
            infos["memory"] = f"RAM: {get_memory_usage_string()}"

        if info_active("weather"):
            weather = get_current_weather()
            if weather:
                if r"{default}" in WEATHER_TEMPLATE:
                    temp = weather["temp"]
                    feels_like = weather["feels_like"]
                    description = weather["description"]
                    description = description.lower()
                    humidity = weather["humidity"]
                    wind_speed = weather["wind_speed"]
                    weather_string = f"{temp}°F | feels {feels_like}°F | {description} | hum: {humidity}% | wind {wind_speed}mph"
                    infos["weather"] = weather_string
                else:
                    weather_infos = [
                        "temp",
                        "feels_like",
                        "description",
                        "description_lowercase",
                        "humidity",
                        "wind_speed",
                    ]
                    weather_string = WEATHER_TEMPLATE
                    for key in weather_infos:
                        if key in weather:
                            weather_string = weather_string.replace(
                                f"{{{key}}}", weather[key]
                            )
                    if weather_string[-1] == "\n":
                        weather_string = weather_string[
                            :-1
                        ]  # strip weird extra newline that i think the weather template is giving us

                infos["weather"] = weather_string
            else:
                infos["weather"] = "Loading weather..."

        if info_active("download"):
            down_speed = get_download_speed()
            if down_speed is None:
                infos["download"] = "Loading... "
            else:
                infos["download"] = f"{down_speed:.2f}"

        if info_active("upload"):
            up_speed = get_upload_speed()
            if up_speed is None:
                infos["upload"] = "Loading... "
            else:
                infos["upload"] = f"{up_speed:.2f}"

        if info_active("lyrics"):
            if playing and current_lyrics:
                track_item = track["item"]
                total_ms = track_item["duration_ms"]
                elapsed_ms = track["progress_ms"] + (now - poll_stamp) * 1000
                elapsed_ms = min(elapsed_ms, total_ms)

                times = [lyric.time * 1000 for lyric in current_lyrics]
                lyrics: list = [lyric.text for lyric in current_lyrics]
                best_index = bisect.bisect_right(times, elapsed_ms) - 1
                if best_index != -1:
                    best_lyric = lyrics[best_index]
                    if not best_lyric.strip():  # meaning instrumental or something
                        infos["lyrics"] = "♪"
                    else:
                        infos["lyrics"] = (
                            f"♪ {scroll_text(best_lyric.strip(), iterator, 40, 2)} ♪"
                        )
                        # infos["lyrics"] = f"♪ {lyrics[best_index].lstrip()} ♪"

                else:
                    infos["lyrics"] = "♪"

            else:
                infos["lyrics"] = ""

        if info_active("day_name"):
            infos["day_name"] = datetime.now().strftime("%A")

        if info_active("day"):
            infos["day"] = datetime.now().day

        if info_active("month"):
            infos["month"] = datetime.now().month

        if info_active("year"):
            infos["year"] = datetime.now().year

        if info_active("afk"):
            if IS_AFK:
                infos["afk"] = AFK_MESSAGE
            else:
                infos["afk"] = ""

        if any_info_active(
            [
                "uptime",
                "uptime_days",
                "uptime_hours",
                "uptime_minutes",
                "uptime_seconds",
            ]
        ):
            if info_active("uptime"):
                parts = get_uptime_parts()
                days = parts["days"]
                hours = parts["hours"]
                minutes = parts["minutes"]
                seconds = parts["seconds"]
                i_really_dont_know_what_to_name_this = []
                if days > 0:
                    i_really_dont_know_what_to_name_this.append(f"{days}d")
                if hours > 0:
                    i_really_dont_know_what_to_name_this.append(f"{hours}h")
                if minutes > 0:
                    i_really_dont_know_what_to_name_this.append(f"{minutes}m")

                infos["uptime"] = "Uptime: " + ", ".join(
                    i_really_dont_know_what_to_name_this
                )
            else:
                parts = get_uptime_parts()
                days = parts["days"]
                hours = parts["hours"]
                minutes = parts["minutes"]
                seconds = parts["seconds"]

                infos["uptime_days"] = days
                infos["uptime_hours"] = hours
                infos["uptime_minutes"] = minutes
                infos["uptime_seconds"] = seconds

        if any_info_active(
            [
                # "countdown",
                "countdown_days",
                "countdown_hours",
                "countdown_minutes",
                "countdown_seconds",
            ]
        ):
            right_neow = datetime.now()
            countdown_date = parse_date(COUNTDOWN_DATE)
            difference = countdown_date - right_neow
            parts = get_timedelta_parts(difference)

            days = parts["days"]
            hours = parts["hours"]
            minutes = parts["minutes"]
            seconds = parts["seconds"]

            infos["countdown_days"] = days
            infos["countdown_hours"] = hours
            infos["countdown_minutes"] = minutes
            infos["countdown_seconds"] = seconds

        if DEBUG:
            # debug("CHATBOX: " + chatbox[:15] + "...")
            # debug("\n" + chatbox)
            pass

        # ordered_infos = [infos[key] for key in ACTIVE_INFOS if key in infos]

        # shitty dynamic max chars system, im sure theres way better ways of what i wanna do but i dont wanna do it so bleehhhhh
        # chatbox_length = sum(
        #     len(info.replace("[NAME_PLACEHOLDER]", "")) for info in ordered_infos
        # )
        # max_characters_to_not_overflow = max(0, 142 - len("..." * 2) - chatbox_length)
        # for idx, info in enumerate(ordered_infos):
        #     if "[NAME_PLACEHOLDER]" in info:
        #         ordered_infos[idx] = info.replace(
        #             "[NAME_PLACEHOLDER]",
        #             scroll_text(
        #                 track["item"]["name"], iterator, max_characters_to_not_overflow
        #             ),
        #         )

        current_page = (iterator // ITERATIONS_FOR_PAGE_CHANGE) % len(TEMPLATES)
        # print(current_page)
        chatbox: str = TEMPLATES[current_page]
        # for info in ordered_infos:
        #     chatbox += info
        # chatbox = chatbox.strip("\n")
        for key in infos:
            # print(f"{{key}}")
            chatbox = chatbox.replace(f"{{{key}}}", str(infos[key]))

        temp_chatbox = ""
        for line in chatbox.splitlines(True):
            if line != "\n":
                temp_chatbox += line
        chatbox = temp_chatbox
        chatbox = chatbox.strip("\n")

        invis = "\u0003\u001f"
        if INVISIBLE_BACKGROUND:
            if len(chatbox) >= (143 - len(invis)):
                chatbox = chatbox[: 143 - len(invis) - 1]
            chatbox += "\u0003\u001f"

        set_chatbox_to = ""
        if chatbox_is_shown:
            set_chatbox(chatbox)
            set_chatbox_to = chatbox
        elif last_chatbox != "":
            set_chatbox("")
            set_chatbox_to = ""

        last_chatbox = set_chatbox_to

        iterator += 1
        if iterator > 0 and iterator % ITERATIONS_FOR_MESSAGE_CHANGE == 0:
            current_silly_message_index = (current_silly_message_index + 1) % len(
                SILLY_MESSAGES
            )
            # iterator = 0

        time.sleep(1)

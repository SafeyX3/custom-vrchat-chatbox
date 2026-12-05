# hello person reading this here is my explanation of the setup

you will need some packages in your pip, so either do `pip install -r requirements.txt` or run this command

```bash
pip install GPUtil keyboard lrclibapi psutil pykakasi pylrc python-dotenv python-osc PyYAML requests speedtest-cli spotipy syncedlyrics "git+https://github.com/cyberkitsune/tinyoscquery.git"
```

---

you will need to set up spotify for developers and open up the developer dashboard

im not gonna tell you how to set it up so google it (or if you know me as a friend, u can dm me dw)

then create an app, name it whatever, app description whatever, make the redirect URI `https://example.com/`, and toggle **Web API** and **Web Playback SDK**

then from the app grab the client id and generate a client secret, make a `.env` file, and set it up like this

```env
CLIENT_ID=[client id here]
CLIENT_SECRET=[client secret here]
```

then whenever you run the program. it will open something in your web brower, just listen to the instructions from the console

it will likely tell you to paste where you were redirected, so do that

---

then, i recommend for lrclib to make an application with it

just go onto [lrclib.net/developers](https://lrclib.net/developers), make an account, and make an application

then in your `.env` set 

```env
LRCLIB_APPLICATION_ID=[application id]
```

---

if any other errors pop up tell me and i will take a look !!!!!!!

also if you want anything else easily configurable lmk i can edit my code

also if youre wondeirng about inconsistent commenting i just place them randomly when i feel like it (rarely) so

ALSO theres some stuff here that can toggle stuff in vrchat when music is playing (for example, i have it toggle my headphones!!!), if you want to know how to set this up in unity u can message me or something

credits to [lrclib](https://lrclib.net/), [lrcred](https://lrc.red/), [lrcmux](https://lrcmux.dev/), and [megalobiz](https://megalobiz.com/) for the lyrics

# <img src="/docs/icon/icon.png?raw=true" height="48"> Jyut Dictionary - A free, open-source, offline Cantonese dictionary

/jyːt ˈdɪkʃənɛɹi/

Look up words from multiple dictionaries in Cantonese or Mandarin, with Traditional Chinese, Simplified Chinese, Jyutping, Pinyin, and English input.

### [Download now for macOS, Windows, and Ubuntu!](https://jyutdictionary.com/#download-program)
<a href="https://apps.apple.com/app/jyut-dictionary/id6822985917">
  <img src="/docs/badges/app_store.svg" alt="Download on the App Store" height="40">
</a>

## Features

### Vast number of entries.
Jyut Dictionary gives you access to CEDICT, CC-CANTO, words.hk 粵典, the Unihan database, 開放詞典, and Chinese sentences from Tatoeba, all completely offline. Plus, you can download and add more dictionaries to the program. That's over 200,000 entries and 100,000 sentences to search from!

<img src="/docs/screenshots/mac/search.png?raw=true" style="margin: 5px">

### Search quickly.
Results appear in a list as you type, so it's faster and easier to find what you're looking for. Plus, your search history is saved if you want to go back to a word you've looked up before.

<img src="/docs/screenshots/mac/search_animated.gif?raw=true" style="margin: 5px">

### Search with your preferred input method.
Jyut Dictionary supports entry with Traditional Chinese, Simplified Chinese, Jyutping, Pinyin, and English.

<img src="/docs/screenshots/mac/search_options.gif?raw=true" style="margin: 5px">

### Localized.
Use the dictionary in English, French, Simplified and Traditional Cantonese, or Simplified and Traditional Chinese.

<img src="/docs/screenshots/mac/search_localization.gif?raw=true" style="margin: 5px">

### Customizable.
Prefer to see only Traditional Chinese? Maybe hide Pinyin? Change the colours of the words or disable them altogether? Do that with a plethora of settings options!

<img src="/docs/screenshots/mac/settings.png?raw=true" style="margin: 5px">

## Project structure

The project contains three subdirectories under `src`: `android`, `dictionaries`, `desktop`, and `ios`.

### android

This folder contains the source code for the Android app + tests.

Kotlin files are divided into several subdirectories under `app/src/main/java/com/aaronhktan/cantonesedictionary`:
- `data`: Data that lives for the lifetime of the app (since I'm not using a dependency injection framework).
- `logic`: definitions for search and entry classes, as well as other backend logic.
- `ui`: UI components, such as the list view or search bar.

C++ files are divided into several subdirectories under `app/src/main/cpp`: These are vendored implementations to implement the REGEXP function for sqlite3, including `pcre2`, `sqlite3` amalgamation headers, and `sqlite3-pcre2`.

Assets are located under `app/src/main/assets`: For the most part, these are code licence files.

### dictionaries

This folder contains several Python3 scripts that convert the various online Cantonese/Written Chinese dictionaries into the dictionary format used by Jyut Dictionary. However, for copyright reasons, data for these sources may not be included in this repository. Selected sources include:
- CC-CEDICT and CC-CEDICT-compatible dictionaries (in .u8 and .xml format), such as:
  - **[CC-CEDICT](https://cc-cedict.org/editor/editor.php?handler=Download)**
  - **[CC-CANTO](https://cantonese.org/download.html)**
  - **[CFDICT](https://chine.in/mandarin/dictionnaire/)**
  - **[HanDeDict](https://handedict.zydeo.net/de)**
- **[ABC Chinese-English Dictionary](https://wenlin.com/abc)**
- **[ABC Cantonese-English Dictionary](https://wenlin.co/wow/Project:Jyut)**
- **[CUHK 現代標準漢語與粵語對照資料庫](https://apps.itsc.cuhk.edu.hk/hanyu/Page/Cover.aspx)**
- **[CantoDict](https://www.cantonese.sheik.co.uk/)**
- **[Cross-Straits Language Database (兩岸詞典)](http://www.chinese-linguipedia.org/)**
  - **[兩岸三地生活差異詞語彙編](https://github.com/g0v/moedict-data-csld/blob/master/%E5%85%A9%E5%B2%B8%E4%B8%89%E5%9C%B0%E7%94%9F%E6%B4%BB%E5%B7%AE%E7%95%B0%E8%A9%9E%E8%AA%9E%E5%BD%99%E7%B7%A8-%E5%90%8C%E5%90%8D%E7%95%B0%E5%AF%A6.csv)**
- **[廣州話正音字典](https://github.com/jyutnet/cantonese-books-data/tree/master/2004_%E5%BB%A3%E5%B7%9E%E8%A9%B1%E6%AD%A3%E9%9F%B3%E5%AD%97%E5%85%B8)**
- **[HSK 3.0 (汉语水平考试 3.0)](https://github.com/elkmovie/hsk30)**
- **[Kaifangcidian 粵語詞典 - 開放詞典](https://www.kaifangcidian.com/han/yue)**
- **[MoEDict (重編國語辭典修訂本)](http://dict.revised.moe.edu.tw/cbdic/)**
- **[Tatoeba](https://tatoeba.org/eng/downloads)**
- **[Unihan Database](https://www.unicode.org/reports/tr38/)**
- **[Wikipedia Article Titles](https://wikipedia.org)**
- **[Wiktionary - English](https://en.wiktionary.org/wiki/Wiktionary:Main_Page)**
- **[words.hk 粵典](https://words.hk/)**

### desktop

This folder contains the source code for the desktop program + tests, as well as a CMakeLists.txt file. Files are divided into several subdirectories:
- `components`: UI components, such as the list view or search bar.
- `dialogs`: dialogs, such as the "update available" notification dialog.
- `logic`: definitions for search and entry classes, as well as other backend logic.
- `platform`: platform-specific files, such as `Info.plist` for the macOS application bundle.
- `resources`: databases, icons, and images.
- `windows`: UI windows of the program, such as the main window.

### ios

This folder contains the source code for the iPhone app + tests. Files are divided into several subdirectories under `CantoneseDictionary`:
- `components`: UI components, such as the list view or search bar.
- `logic`: definitions for search and entry classes, as well as other backend logic.
- `resources`: databases, icons, and images.

## Build and run

### android

This project has minSDK 24 (Nougat) and targetSDK 37. 

**Before building the application, you must provide a dictionary database. Download one from [the website](https://jyutdictionary.com/#download-addon), or build the dictionary database using `parse-set.py` (for CEDICT + CC-CANTO) or `parse-individual.py` (for CFDICT/HanDeDict).**

Place the database, named `dict.db`, in `app/src/main/assets`.

Build in Android Studio.

### desktop

This project requires Qt 6.8 or above.

**Before building the application, you must provide a dictionary database. Download one from [the website](https://jyutdictionary.com/#download-addon), or build the dictionary database using `parse-set.py` (for CEDICT + CC-CANTO) or `parse-individual.py` (for CFDICT/HanDeDict).**

Place the database, named `dict.db`, in `src/desktop/resources/db/`

#### macOS, Windows, Linux: Craft + Qt Creator
1. Install [Craft](https://community.kde.org/Craft).
2. Install various dependencies using Craft:
```
craft libs/qt6
craft karchive
```
3. Set up Qt Creator with a kit from Craft, following instructions [here](https://community.kde.org/Craft#Using_Craft_with_an_IDE).
4. Open CMakeLists.txt in Qt Creator, and define `CMAKE_CXX_FLAGS` as `-DPORTABLE -DDEBUG` in the CMake configuration if you would like to isolate your debug build from any system files.
5. Also in `CMAKE_CXX_FLAGS`, define `-DHAVE_CONFIG_H` to allow miniaudio to compile.
6. Compile and run!

#### Packaging for release

See the READMEs for each platform under `src/desktop/platform/<platform>` for instructions on packaging the built executable.

### ios

This project targets iOS 26 or above. For iPhone Duo support, Xcode 27.2 or above is required.

**Before building the application, you must provide a dictionary database. Download one from [the website](https://jyutdictionary.com/#download-addon), or build the dictionary database using `parse-set.py` (for CEDICT + CC-CANTO) or `parse-individual.py` (for CFDICT/HanDeDict).**

Compress the database using the following command: `aa archive -i dict.db -o dict.db.aar -a lzfse -b 1m` and then place the database, named `dict.db.aar`, in `src/ios/CantoneseDictionary/CantoneseDictionary/resources/db/`.

Then, open `CantoneseDictionary.xcodeproj` and build in Xcode.

## On the roadmap
See the Github issues and projects for more information!

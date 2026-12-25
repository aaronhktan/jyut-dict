#include "logic/search/searchparameters.h"
#include "logic/strings/strings.h"

#include <QBuffer>
#include <QColor>
#include <QCoreApplication>
#include <QFileInfo>
#include <QImage>
#include <QLocale>
#include <QStandardPaths>

#include <unordered_map>

namespace Utils {

std::unordered_map<std::string, QColor> colourMap = {
    {"cmn", QColor{14, 139, 83}},
    {"eng", QColor{100, 76, 143}},
    {"fra", QColor{0, 48, 143}},
    {"deu", QColor{186, 200, 95}},
    {"yue", QColor{173, 31, 90}},
};

std::unordered_map<std::string, QString> languageMap = {
    {"cmn",
     QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::CMN_STRING)},
    {"eng",
     QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::ENG_STRING)},
    {"fra",
     QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::FRA_STRING)},
    {"deu",
     QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::DEU_STRING)},
    {"yue",
     QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::YUE_STRING)},
    {"zho",
     QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::ZHO_STRING)},
};

QMap<QString, std::string> reverseLanguageMap = {
    {QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::CMN_STRING),
     "cmn"},
    {QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::ENG_STRING),
     "eng"},
    {QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::FRA_STRING),
     "fra"},
    {QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::DEU_STRING),
     "deu"},
    {QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::YUE_STRING),
     "yue"},
    {QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::ZHO_STRING),
     "zho"},
};

QMap<SearchParameters, std::string> searchParameterMap = {
    {SearchParameters::SIMPLIFIED,
     QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::SC_STRING)
         .toStdString()},
    {SearchParameters::TRADITIONAL,
     QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::TC_STRING)
         .toStdString()},
    {SearchParameters::JYUTPING,
     QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::JP_STRING)
         .toStdString()},
    {SearchParameters::FUZZY_JYUTPING,
     QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                 Strings::FUZZY_JP_STRING)
         .toStdString()},
    {SearchParameters::PINYIN,
     QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::PY_STRING)
         .toStdString()},
    {SearchParameters::FUZZY_PINYIN,
     QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                 Strings::FUZZY_PY_STRING)
         .toStdString()},
    {SearchParameters::ENGLISH,
     QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::EN_STRING)
         .toStdString()},
    {SearchParameters::AUTO_DETECT,
     QCoreApplication::translate(Strings::STRINGS_CONTEXT, Strings::AD_STRING)
         .toStdString()},
};

QColor getContrastingColour(const QColor &backgroundColour)
{
    auto brightness = backgroundColour.redF() * 0.299
                      + backgroundColour.greenF() * 0.587
                      + backgroundColour.blueF() * 0.114;
    return (brightness > 0.65) ? QColor{0, 0, 0} : QColor{0xFF, 0xFF, 0xFF};
}

QColor getLanguageColour(const std::string &language)
{
    QColor colour;
    try {
        colour = colourMap.at(language);
    } catch ([[maybe_unused]] std::out_of_range &e) {
        colour = QColor{"slategrey"};
    }
    return colour;
}

QString getLanguageFromISO639(const std::string &language)
{
    QString result;
    try {
        result = languageMap.at(language);
    } catch (std::out_of_range &e) {
        QLocale locale{QString::fromStdString(language.c_str())};
        result = locale.languageToString(locale.language());
    }
    return result;
}

std::string getISO639FromLanguage(const QString &language)
{
    std::string result;
    if (reverseLanguageMap.contains(language)) {
        result = reverseLanguageMap[language];
    } else {
        QString str = QLocale{language}.name();
        result = str.mid(0, str.indexOf("_")).toStdString();
    }
    return result;
}

std::string getStringFromSearchParameter(SearchParameters parameter)
{
    std::string result;
    if (searchParameterMap.contains(parameter)) {
        result = searchParameterMap[parameter];
    } else {
        result = "";
    }
    return result;
}

void refreshLanguageMap()
{
    languageMap = {
        {"cmn",
         QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::CMN_STRING)},
        {"eng",
         QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::ENG_STRING)},
        {"fra",
         QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::FRA_STRING)},
        {"deu",
         QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::DEU_STRING)},
        {"yue",
         QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::YUE_STRING)},
        {"zho",
         QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::ZHO_STRING)},
    };

    reverseLanguageMap = {
        {QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::CMN_STRING),
         "cmn"},
        {QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::ENG_STRING),
         "eng"},
        {QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::FRA_STRING),
         "fra"},
        {QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::DEU_STRING),
         "deu"},
        {QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::YUE_STRING),
         "yue"},
        {QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::ZHO_STRING),
         "zho"},
    };

    searchParameterMap = {
        {SearchParameters::SIMPLIFIED,
         QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::SC_STRING)
             .toStdString()},
        {SearchParameters::TRADITIONAL,
         QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::TC_STRING)
             .toStdString()},
        {SearchParameters::JYUTPING,
         QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::JP_STRING)
             .toStdString()},
        {SearchParameters::FUZZY_JYUTPING,
         QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::FUZZY_JP_STRING)
             .toStdString()},
        {SearchParameters::PINYIN,
         QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::PY_STRING)
             .toStdString()},
        {SearchParameters::FUZZY_PINYIN,
         QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::FUZZY_PY_STRING)
             .toStdString()},
        {SearchParameters::ENGLISH,
         QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::EN_STRING)
             .toStdString()},
        {SearchParameters::AUTO_DETECT,
         QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                     Strings::AD_STRING)
             .toStdString()},
    };
}

bool unfoldBasicRegex(const QString &string, std::vector<QString> &out)
{
    std::vector<QString> stringPossibilities;
    // Invariant: there must be only one set of parentheses and one question mark
    if (string.count("(") > 1 || string.count(")") > 1
        || string.count("?") > 1) {
        return false;
    }

    // If there is a parenthesis, then all of the options must be checked
    if (string.indexOf("(") != -1 && string.indexOf(")") != -1) {
        int startIdx = string.indexOf("(") + 1;
        int endIdx = string.indexOf(")");

        int orIdx = string.indexOf("|");
        while (orIdx != -1) {
            stringPossibilities.push_back(
                string.mid(0, string.indexOf("("))
                + string.mid(startIdx, orIdx - startIdx)
                + string.mid(string.indexOf(")") + 1));
            startIdx = orIdx + 1;
            orIdx = string.indexOf("|", startIdx);
        }
        stringPossibilities.push_back(string.mid(0, string.indexOf("("))
                                      + string.mid(startIdx, endIdx - startIdx)
                                      + string.mid(string.indexOf(")") + 1));
    } else {
        stringPossibilities.push_back(string);
    }

    // If there is a "?", then the initial with and the initial without
    // that optional character should be considered
    for (const auto &s : stringPossibilities) {
        int regexIdx = s.indexOf("?");
        if (regexIdx == -1) {
            out.push_back(s);
        } else if (regexIdx == 0) {
            QString tmp{s};
            out.push_back(tmp.replace(0, 1, ""));
        } else {
            QString tmp{s};
            out.push_back(tmp.replace(regexIdx - 1, 2, ""));
            tmp = s;
            out.push_back(tmp.replace(regexIdx, 1, ""));
        }
    }

    return true;
}

QString imageToHtml(const QString &path, int size, qreal pixelRatio)
{
    const int px = qRound(size * pixelRatio);
    const QImage image = QImage{path}.scaled(px,
                                             px,
                                             Qt::KeepAspectRatio,
                                             Qt::SmoothTransformation);

    QByteArray bytes;
    QBuffer buffer(&bytes);
    buffer.open(QIODevice::WriteOnly);
    image.save(&buffer, "PNG");

    return QString("<img src=\"data:image/png;base64,%1\" "
                   "width=\"%2\" height=\"%2\" "
                   "style=\"vertical-align: middle;\">")
        .arg(QString::fromLatin1(bytes.toBase64()), QString::number(size));
}

QString getLocalLicenseFolderPath()
{
#ifdef Q_OS_DARWIN
    QFileInfo localFile{
        QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation)
        + "/licenses/"};
#elif defined(Q_OS_WIN)
    QFileInfo localFile{
        QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation)
        + "/licenses/"};
#else
    QFileInfo localFile{
        QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation)
        + "/licenses/"};
#endif
    return localFile.absoluteFilePath();
}

QString getBundleLicenseFolderPath()
{
#ifdef Q_OS_DARWIN
    QFileInfo bundleFile{QCoreApplication::applicationDirPath()
                         + "/../Resources/licenses/"};
#elif defined(Q_OS_WIN)
    QFileInfo bundleFile{QCoreApplication::applicationDirPath() + "./"};
#else
#ifdef APPIMAGE
    QFileInfo bundleFile{QCoreApplication::applicationDirPath()
                         + "/../share/jyut-dict/licenses/"};
#elif defined(DEBUG)
    QFileInfo bundleFile{"./"};
#else
    QFileInfo bundleFile{"/usr/share/jyut-dict/licenses/"};
#endif
#endif
    return bundleFile.absoluteFilePath();
}

QString getLicenseFolderPath()
{
#ifdef PORTABLE
    return getBundleLicenseFolderPath();
#else
    return getLocalLicenseFolderPath();
#endif
}
} // namespace Utils

#include "examplecontentwidget.h"

#include "dialogs/entryspeakerrordialog.h"
#include "logic/example/example.h"
#include "logic/example/translationset.h"
#include "logic/settings/settings.h"
#include "logic/settings/settingsutils.h"
#include "logic/strings/strings.h"
#ifdef Q_OS_MAC
#include "logic/utils/utils_mac.h"
#elif defined (Q_OS_LINUX)
#include "logic/utils/utils_linux.h"
#elif defined(Q_OS_WIN)
#include "logic/utils/utils_windows.h"
#endif
#include "logic/utils/utils_qt.h"

#include <QCoreApplication>
#include <QEvent>
#include <QGridLayout>
#include <QLabel>
#include <QResizeEvent>
#include <QTimer>

ExampleContentWidget::ExampleContentWidget(QWidget *parent)
    : QWidget{parent}
    , _settings{Settings::getSettings(this)}
    , _exampleLayout{new QGridLayout{this}}
{
    _speaker = std::make_unique<EntrySpeaker>();

    _exampleLayout->setSizeConstraint(QLayout::SetMinAndMaxSize);
}

ExampleContentWidget::~ExampleContentWidget()
{
    cleanupLabels();
}

void ExampleContentWidget::changeEvent(QEvent *event)
{
    if (event->type() == QEvent::PaletteChange && !_paletteRecentlyChanged) {
        // QWidget emits a palette changed event when setting the stylesheet
        // So prevent it from going into an infinite loop with this timer
        _paletteRecentlyChanged = true;
        QTimer::singleShot(10, this, [this] { _paletteRecentlyChanged = false; });

        // Set the style to match whether the user started dark mode
        setStyle(Utils::isDarkMode());
    }
    if (event->type() == QEvent::LanguageChange) {
        translateUI();
        setStyle(Utils::isDarkMode());
    }
    QWidget::changeEvent(event);
}

void ExampleContentWidget::setTranslationSet(const TranslationSet &set)
{
    cleanupLabels();

    if (set.isEmpty()) {
        return;
    }

    _exampleLayout->setContentsMargins(10, 0, 10, 10);

    std::span<const Translation::Translation> translations
        = set.getTranslations();
    for (size_t i = 0; i < translations.size(); i++) {
        std::string number = std::to_string(i + 1);
        _exampleNumberLabels.push_back(new QLabel{number.c_str(), this});
        int definitionNumberWidth = _exampleNumberLabels.back()
                                        ->fontMetrics()
                                        .boundingRect("999")
                                        .width();
        _exampleNumberLabels.back()->setFixedWidth(definitionNumberWidth);

        _exampleLabels.push_back(
            new QLabel{QString::fromStdString(translations[i].content).trimmed(),
                       this});
        _exampleLabels.back()->setProperty("language",
                                           translations[i].language.c_str());
        _exampleLabels.back()->setWordWrap(true);
        _exampleLabels.back()->setTextInteractionFlags(
            Qt::TextSelectableByMouse);

        _exampleLayout->addWidget(_exampleNumberLabels[i],
                                  static_cast<int>(i + 9),
                                  0,
                                  Qt::AlignTop);
        _exampleLayout->addWidget(_exampleLabels[i],
                                  static_cast<int>(i + 9),
                                  1,
                                  Qt::AlignTop);
    }

    setStyle(Utils::isDarkMode());
}

void ExampleContentWidget::setExampleVector(std::span<const Example> examples)
{
    cleanupLabels();

    if (examples.empty()) {
        return;
    }

    _exampleLayout->setVerticalSpacing(0);
    _exampleLayout->setContentsMargins(10, 0, 10, 0);

    for (size_t i = 0; i < examples.size(); i++) {
        std::string number = std::to_string(i + 1);
        _exampleNumberLabels.push_back(new QLabel{number.c_str(), this});
        int definitionNumberWidth = _exampleNumberLabels.back()
                                        ->fontMetrics()
                                        .boundingRect("999")
                                        .width();
        _exampleNumberLabels.back()->setFixedWidth(definitionNumberWidth);

        Example example = examples[i];

        QString simplified
            = QString::fromStdString(example.getSimplified()).trimmed();
        _simplifiedLabels.push_back(new QLabel{simplified, this});
        _simplifiedLabels.back()->setWordWrap(true);
        _simplifiedLabels.back()->setTextInteractionFlags(
            Qt::TextSelectableByMouse);

        QString traditional
            = QString::fromStdString(example.getTraditional()).trimmed();
        _traditionalLabels.push_back(new QLabel{traditional, this});
        _traditionalLabels.back()->setWordWrap(true);
        _traditionalLabels.back()->setTextInteractionFlags(
            Qt::TextSelectableByMouse);

        CantoneseOptions cantoneseOptions
            = Settings::getSettings()
                  ->value("Preview/cantonesePronunciationOptions",
                          QVariant::fromValue(CantoneseOptions::RAW_JYUTPING))
                  .value<CantoneseOptions>();
        // Do the same thing for mandarin
        MandarinOptions mandarinOptions
            = Settings::getSettings()
                  ->value("Preview/mandarinPronunciationOptions",
                          QVariant::fromValue(MandarinOptions::PRETTY_PINYIN))
                  .value<MandarinOptions>();

        QString cantonesePronunciation = QString::fromStdString(
                                             example.getCantonesePhonetic(
                                                 cantoneseOptions))
                                             .trimmed();
        QString cantoneseSpeechText = QString::fromStdString(
                                          example.getCantonesePhonetic(
                                              CantoneseOptions::RAW_JYUTPING))
                                          .trimmed();
        _cantoneseLabels.push_back(new QLabel{this});
        _cantoneseLabels.back()->setWordWrap(true);
        _cantoneseLabels.back()->setTextInteractionFlags(
            Qt::TextSelectableByMouse | Qt::LinksAccessibleByMouse);
        _cantoneseLabels.back()->setFocusPolicy(Qt::NoFocus);
        _cantoneseLabels.back()->setProperty("pronunciation",
                                             cantonesePronunciation);
        connect(_cantoneseLabels.back(),
                &QLabel::linkActivated,
                this,
                [this, cantoneseSpeechText, traditional]() {
                    speakCantonese(cantoneseSpeechText, traditional);
                });

        QString mandarinPronunciation = QString::fromStdString(
                                            example.getMandarinPhonetic(
                                                mandarinOptions))
                                            .trimmed();
        QString mandarinSpeechText = QString::fromStdString(
                                         example.getMandarinPhonetic(
                                             MandarinOptions::NUMBERED_PINYIN))
                                         .trimmed();
        _mandarinLabels.push_back(new QLabel{this});
        _mandarinLabels.back()->setWordWrap(true);
        _mandarinLabels.back()->setTextInteractionFlags(
            Qt::TextSelectableByMouse | Qt::LinksAccessibleByMouse);
        _mandarinLabels.back()->setFocusPolicy(Qt::NoFocus);
        _mandarinLabels.back()->setProperty("pronunciation",
                                            mandarinPronunciation);
        connect(_mandarinLabels.back(),
                &QLabel::linkActivated,
                this,
                [this, mandarinSpeechText, traditional]() {
                    speakMandarin(mandarinSpeechText, traditional);
                });

        TranslationSet targetTranslationSet = example.getTranslationSets()[0];
        QString content = QString::fromStdString(
                              targetTranslationSet.getTranslations()[0].content)
                              .trimmed();
        _exampleLabels.push_back(new QLabel{content, this});
        _exampleLabels.back()->setProperty("language",
                                           targetTranslationSet
                                               .getTranslations()[0]
                                               .language.c_str());
        _exampleLabels.back()->setWordWrap(true);
        _exampleLabels.back()->setTextInteractionFlags(
            Qt::TextSelectableByMouse);

        _exampleLanguage.push_back(new QLabel{this});
        _exampleLanguage.back()
            ->setProperty("language", example.getSourceLanguage().c_str());
        _exampleLanguage.back()->setText(
            Utils::getLanguageFromISO639(_exampleLanguage.back()
                                             ->property("language")
                                             .toString()
                                             .toStdString())
                .trimmed());
        _exampleLanguage.back()->setObjectName("exampleLanguage");

        addLabelsToLayout(
            _exampleLayout,
            static_cast<int>(i),
            _exampleNumberLabels[i],
            _simplifiedLabels[i],
            _traditionalLabels[i],
            _cantoneseLabels[i],
            _mandarinLabels[i],
            _exampleLabels[i],
            _exampleLanguage[i],
            Settings::getSettings()
                ->value("Preview/phoneticOptions",
                        QVariant::fromValue(
                            EntryPhoneticOptions::PREFER_CANTONESE))
                .value<EntryPhoneticOptions>(),
            Settings::getSettings()
                ->value("characterOptions",
                        QVariant::fromValue(
                            EntryCharactersOptions::PREFER_TRADITIONAL))
                .value<EntryCharactersOptions>());
    }

    setStyle(Utils::isDarkMode());
}

void ExampleContentWidget::translateUI(void)
{
    for (const auto &label : _exampleLanguage) {
        label->setText(Utils::getLanguageFromISO639(
                           label->property("language").toString().toStdString())
                           .trimmed());
        label->resize(label->sizeHint());
    }
}

void ExampleContentWidget::setStyle(bool use_dark)
{
    const int interfaceSize = static_cast<int>(
        _settings
            ->value("Interface/size",
                    QVariant::fromValue(Settings::InterfaceSize::NORMAL))
            .value<Settings::InterfaceSize>());
    const int bodyFontSize = Settings::bodyFontSize.at(
        static_cast<unsigned long>(interfaceSize - 1));
    const int bodyFontSizeHan = Settings::bodyFontSizeHan.at(
        static_cast<unsigned long>(interfaceSize - 1));

    const QString exampleNumberStyleSheet = "QLabel { "
                                            "   color: %1; "
                                            "   font-size: %2px; "
                                            "}";
    const QColor textColour = use_dark
                                  ? QColor{Utils::LABEL_TEXT_COLOUR_DARK_R,
                                           Utils::LABEL_TEXT_COLOUR_DARK_G,
                                           Utils::LABEL_TEXT_COLOUR_DARK_B}
                                  : QColor{Utils::LABEL_TEXT_COLOUR_LIGHT_R,
                                           Utils::LABEL_TEXT_COLOUR_LIGHT_R,
                                           Utils::LABEL_TEXT_COLOUR_LIGHT_R};
    for (const auto &label : _exampleNumberLabels) {
        label->setStyleSheet(
            exampleNumberStyleSheet.arg(textColour.name()).arg(bodyFontSize));
    }

    const int borderRadius = static_cast<int>(bodyFontSize * 5 / 6);
    const int padding = bodyFontSize / 6;
    const int paddingHorizontal = bodyFontSize / 4;
    for (const auto &label : _exampleLanguage) {
        const QString sourceStyleSheet = "QLabel { "
                                         "   background: %1; "
                                         "   border-radius: %2px; "
                                         "   color: %3; "
                                         "   font-size: %4px; "
                                         "   padding: %5px; "
                                         "   padding-left: %6px; "
                                         "   padding-right: %6px; "
                                         "} ";
        const QColor languageColour = Utils::getLanguageColour(
            Utils::getISO639FromLanguage(label->text().trimmed()));
        const QColor languageTextColour = Utils::getContrastingColour(
            languageColour);
        label->setStyleSheet(sourceStyleSheet.arg(languageColour.name())
                                 .arg(borderRadius)
                                 .arg(languageTextColour.name())
                                 .arg(bodyFontSize)
                                 .arg(padding)
                                 .arg(paddingHorizontal));
        label->setText(Utils::getLanguageFromISO639(
                           label->property("language").toString().toStdString())
                           .trimmed());
        label->setMinimumHeight(borderRadius * 2);
        label->resize(label->sizeHint());
    }

    const QString chineseStyleSheet = "QLabel { "
                                      "   font-size: %1px; "
                                      "   padding-left: 2px; "
                                      "}";
    for (const auto &label : _simplifiedLabels) {
#ifdef Q_OS_WIN
        QFont font{"Microsoft YaHei", bodyFontSizeHan};
        font.setStyleHint(QFont::System, QFont::PreferAntialias);
        label->setFont(font);
#endif
        label->setStyleSheet(chineseStyleSheet.arg(bodyFontSizeHan));
    }
    for (const auto &label : _traditionalLabels) {
#ifdef Q_OS_WIN
        QFont font{"Microsoft YaHei", bodyFontSizeHan};
        font.setStyleHint(QFont::System, QFont::PreferAntialias);
        label->setFont(font);
#endif
        label->setStyleSheet(chineseStyleSheet.arg(bodyFontSizeHan));
    }

    const QString pronunciationStyleSheet = "QLabel { "
                                            "   color: %1; "
                                            "   font-size: %2px; "
                                            "   padding-left: 2px; "
                                            "}";
    for (const auto &label : _cantoneseLabels) {
        label->setStyleSheet(
            pronunciationStyleSheet.arg(textColour.name(),
                                        QString::number(bodyFontSize)));
        QString pronunciation{label->property("pronunciation").toString()};
        QString text{"<a href=\"#\" style=\"color: %1; text-decoration: none\">"
                     "%3 %4</a>"};
        text = text.arg(
            textColour.name(),
            Utils::imageToHtml(use_dark ? ":/images/speak_inverted_small.png"
                                        : ":/images/speak_small.png",
                               bodyFontSize,
                               label->devicePixelRatioF()),
            pronunciation);
        label->setText(text);
    }
    for (const auto &label : _mandarinLabels) {
        label->setStyleSheet(
            pronunciationStyleSheet.arg(textColour.name(),
                                        QString::number(bodyFontSize)));
        QString pronunciation{label->property("pronunciation").toString()};
        QString text{"<a href=\"#\" style=\"color: %1; text-decoration: none\">"
                     "%3 %4</a>"};
        text = text.arg(
            textColour.name(),
            Utils::imageToHtml(use_dark ? ":/images/speak_inverted_small.png"
                                        : ":/images/speak_small.png",
                               bodyFontSize,
                               label->devicePixelRatioF()),
            pronunciation);
        label->setText(text);
    }

    const QString exampleStyleSheet = "QLabel { "
                                      "   font-size: %1px; "
                                      "   padding-left: 2px; "
                                      "}";
    for (const auto &label : _exampleLabels) {
        if (label->property("language").toString().trimmed() == "cmn"
            || label->property("language").toString().trimmed() == "yue") {
            label->setStyleSheet(exampleStyleSheet.arg(bodyFontSizeHan));
#ifdef Q_OS_WIN
            QFont font{"Microsoft YaHei", bodyFontSizeHan};
            font.setStyleHint(QFont::System, QFont::PreferAntialias);
            label->setFont(font);
#endif
        } else {
            label->setStyleSheet(exampleStyleSheet.arg(bodyFontSize));
#ifdef Q_OS_WIN
            QFont font{"Microsoft YaHei", bodyFontSize};
            font.setStyleHint(QFont::System, QFont::PreferAntialias);
            label->setFont(font);
#endif
        }
    }
}

void ExampleContentWidget::addLabelsToLayout(
    QGridLayout *layout,
    int rowNumber,
    QLabel *exampleNumberLabel,
    QLabel *simplifiedLabel,
    QLabel *traditionalLabel,
    QLabel *cantoneseLabel,
    QLabel *mandarinLabel,
    QLabel *exampleLabel,
    QLabel *exampleLanguage,
    EntryPhoneticOptions phoneticOptions,
    EntryCharactersOptions characterOptions)
{
    layout->addWidget(exampleNumberLabel, rowNumber * 10, 0, 1, 1);

    layout->addWidget(exampleLanguage, rowNumber * 10, 1, 1, 1, Qt::AlignLeft);

    // Add the first character option
    switch (characterOptions) {
    case EntryCharactersOptions::ONLY_SIMPLIFIED:
        traditionalLabel->setVisible(false);
    case EntryCharactersOptions::PREFER_SIMPLIFIED:
        if (simplifiedLabel->text().isEmpty()) {
            simplifiedLabel->setVisible(false);
            break;
        }
        layout->addWidget(simplifiedLabel,
                          rowNumber * 10 + 1,
                          1,
                          1,
                          -1,
                          Qt::AlignTop);
        break;
    case EntryCharactersOptions::ONLY_TRADITIONAL:
        simplifiedLabel->setVisible(false);
    case EntryCharactersOptions::PREFER_TRADITIONAL:
        if (traditionalLabel->text().isEmpty()) {
            traditionalLabel->setVisible(false);
            break;
        }
        layout->addWidget(traditionalLabel,
                          rowNumber * 10 + 1,
                          1,
                          1,
                          -1,
                          Qt::AlignTop);
        break;
    }

    // Add the second character label (if applicable)
    switch (characterOptions) {
    case EntryCharactersOptions::PREFER_SIMPLIFIED:
        if (traditionalLabel->text().isEmpty()) {
            traditionalLabel->setVisible(false);
            break;
        }
        layout->addWidget(traditionalLabel,
                          rowNumber * 10 + 2,
                          1,
                          1,
                          -1,
                          Qt::AlignTop);
        break;
    case EntryCharactersOptions::PREFER_TRADITIONAL:
        if (simplifiedLabel->text().isEmpty()) {
            simplifiedLabel->setVisible(false);
            break;
        }
        layout->addWidget(simplifiedLabel,
                          rowNumber * 10 + 2,
                          1,
                          1,
                          -1,
                          Qt::AlignTop);
        break;
    default:
        break;
    }

    // Add the first phonetic label
    switch (phoneticOptions) {
    case EntryPhoneticOptions::ONLY_CANTONESE:
        mandarinLabel->setVisible(false);
    case EntryPhoneticOptions::PREFER_CANTONESE:
        if (cantoneseLabel->property("pronunciation").toString().isEmpty()) {
            cantoneseLabel->setVisible(false);
            break;
        }
        layout->addWidget(cantoneseLabel,
                          rowNumber * 10 + 3,
                          1,
                          1,
                          -1,
                          Qt::AlignTop);
        break;
    case EntryPhoneticOptions::ONLY_MANDARIN:
        cantoneseLabel->setVisible(false);
    case EntryPhoneticOptions::PREFER_MANDARIN:
        if (mandarinLabel->property("pronunciation").toString().isEmpty()) {
            mandarinLabel->setVisible(false);
            break;
        }
        layout->addWidget(mandarinLabel,
                          rowNumber * 10 + 3,
                          1,
                          1,
                          -1,
                          Qt::AlignTop);
        break;
    }

    // Add the second phonetic label (if applicable)
    switch (phoneticOptions) {
    case EntryPhoneticOptions::PREFER_CANTONESE:
        if (mandarinLabel->property("pronunciation").toString().isEmpty()) {
            mandarinLabel->setVisible(false);
            break;
        }
        layout->addWidget(mandarinLabel,
                          rowNumber * 10 + 4,
                          1,
                          1,
                          -1,
                          Qt::AlignTop);
        break;
    case EntryPhoneticOptions::PREFER_MANDARIN:
        if (cantoneseLabel->property("pronunciation").toString().isEmpty()) {
            cantoneseLabel->setVisible(false);
            break;
        }
        layout->addWidget(cantoneseLabel,
                          rowNumber * 10 + 4,
                          1,
                          1,
                          -1,
                          Qt::AlignTop);
        break;
    default:
        break;
    }

    layout->addWidget(exampleLabel, rowNumber * 10 + 5, 1, 1, -1, Qt::AlignTop);
    if (exampleLabel->text().isEmpty()) {
        exampleLabel->setVisible(false);
    }

    _spaceLabels.push_back(new QLabel{" "});
    layout->addWidget(_spaceLabels.back(),
                      rowNumber * 10 + 6,
                      1,
                      1,
                      -1);
}

void ExampleContentWidget::cleanupLabels()
{
    clearLabelVector(_exampleNumberLabels);
    clearLabelVector(_simplifiedLabels);
    clearLabelVector(_traditionalLabels);
    clearLabelVector(_cantoneseLabels);
    clearLabelVector(_mandarinLabels);
    clearLabelVector(_exampleLabels);
    clearLabelVector(_exampleLanguage);
    clearLabelVector(_spaceLabels);
}

void ExampleContentWidget::clearLabelVector(std::vector<QLabel *> &vector)
{
    for (const auto &label : vector) {
        _exampleLayout->removeWidget(label);
        delete label;
    }
    vector.clear();
}

void ExampleContentWidget::speakCantonese(const QString &jyutping,
                                          const QString &characters)
{
    QString cantonese = jyutping;
    const TextToSpeech::SpeakerBackend backend
        = Settings::getSettings()
              ->value(
                  "Advanced/"
                  "CantoneseTextToSpeech::SpeakerBackend",
#ifdef Q_OS_LINUX
                  QVariant::fromValue(
                      TextToSpeech::SpeakerBackend::GOOGLE_OFFLINE_SYLLABLE_TTS))
#else
                  QVariant::fromValue(TextToSpeech::SpeakerBackend::QT_TTS))
#endif
              .value<TextToSpeech::SpeakerBackend>();
    TextToSpeech::SpeakerVoice voice
        = Settings::getSettings()
              ->value("Advanced/"
                      "CantoneseTextToSpeech::SpeakerVoice",
                      QVariant::fromValue(TextToSpeech::SpeakerVoice::NONE))
              .value<TextToSpeech::SpeakerVoice>();
#ifdef Q_OS_MAC
    if (!_speaker->speakCantonese(cantonese, backend, voice)) {
        return;
    }
#endif
    if ((backend != TextToSpeech::SpeakerBackend::QT_TTS)) {
        cantonese = cantonese.remove("[^A-Za-z0-9 ]");
        if (!_speaker->speakCantonese(cantonese, backend, voice)) {
            return;
        }
    }
    if (!_speaker->speakCantonese(characters, backend, voice)) {
        return;
    }
    showError(QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                          Strings::YUE_ERROR_STRING),
              QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                          Strings::YUE_DESCRIPTION_STRING)
                  .arg(Settings::getCurrentLocale().bcp47Name()));
}

void ExampleContentWidget::speakMandarin(const QString &pinyin,
                                         const QString &characters)
{
    QString mandarin = pinyin;
    const TextToSpeech::SpeakerBackend backend
        = Settings::getSettings()
              ->value(
                  "Advanced/MandarinTextToSpeech::SpeakerBackend",
#ifdef Q_OS_LINUX
                  QVariant::fromValue(
                      TextToSpeech::SpeakerBackend::GOOGLE_OFFLINE_SYLLABLE_TTS))
#else
                  QVariant::fromValue(TextToSpeech::SpeakerBackend::QT_TTS))
#endif
              .value<TextToSpeech::SpeakerBackend>();
    const TextToSpeech::SpeakerVoice voice
        = Settings::getSettings()
              ->value("Advanced/MandarinTextToSpeech::SpeakerVoice",
                      QVariant::fromValue(TextToSpeech::SpeakerVoice::NONE))
              .value<TextToSpeech::SpeakerVoice>();

#ifdef Q_OS_MAC
    if (!_speaker->speakMainlandMandarin(mandarin, backend, voice)) {
        return;
    }
#endif
    if (backend != TextToSpeech::SpeakerBackend::QT_TTS) {
        mandarin = mandarin.remove("[^A-Za-z0-9 ]");
        if (!_speaker->speakMainlandMandarin(mandarin, backend, voice)) {
            return;
        }
    }
    if (!_speaker->speakMainlandMandarin(characters)) {
        return;
    }
    showError(QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                          Strings::ZH_CN_ERROR_STRING),
              QCoreApplication::translate(Strings::STRINGS_CONTEXT,
                                          Strings::ZH_CN_DESCRIPTION_STRING)
                  .arg(Settings::getCurrentLocale().bcp47Name()));
}

void ExampleContentWidget::showError(const QString &reason,
                                     const QString &description)
{
    _message = new EntrySpeakErrorDialog{reason, description, this};
    _message->exec();
}

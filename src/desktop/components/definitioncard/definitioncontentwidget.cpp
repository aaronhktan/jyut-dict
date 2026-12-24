#include "definitioncontentwidget.h"

#include "dialogs/entryspeakerrordialog.h"
#include "logic/entry/entryspeaker.h"
#include "logic/settings/settings.h"
#include "logic/settings/settingsutils.h"
#include "logic/strings/strings.h"
#ifdef Q_OS_MAC
#include "logic/utils/utils_mac.h"
#elif defined(Q_OS_LINUX)
#include "logic/utils/utils_linux.h"
#elif defined(Q_OS_WIN)
#include "logic/utils/utils_windows.h"
#endif
#include "logic/utils/utils_qt.h"

#include <QCoreApplication>
#include <QEvent>
#include <QGridLayout>
#include <QLabel>
#include <QTimer>

DefinitionContentWidget::DefinitionContentWidget(QWidget *parent)
    : QWidget{parent}
    , _settings{Settings::getSettings(this)}
    , _definitionLayout{new QGridLayout{this}}
{
    _speaker = std::make_unique<EntrySpeaker>();

    _definitionLayout->setVerticalSpacing(1);
    _definitionLayout->setContentsMargins(10, 0, 10, 0);
    _definitionLayout->setSizeConstraint(QLayout::SetMinAndMaxSize);
}

DefinitionContentWidget::~DefinitionContentWidget()
{
    cleanupLabels();
}

void DefinitionContentWidget::changeEvent(QEvent *event)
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
        setStyle(Utils::isDarkMode());
    }
    QWidget::changeEvent(event);
}

void DefinitionContentWidget::setDefinitions(
    std::span<const Definition::Definition> definitions)
{
    cleanupLabels();

    int rowNumber = 0;
    for (size_t i = 0; i < definitions.size(); i++) {
        std::string number = std::to_string(i + 1);

        _definitionNumberLabels.push_back(new QLabel{number.c_str(), this});
        int definitionNumberWidth = _definitionNumberLabels.back()
                                        ->fontMetrics()
                                        .boundingRect("999")
                                        .width();
        _definitionNumberLabels.back()->setFixedWidth(definitionNumberWidth);
        _definitionLayout->addWidget(_definitionNumberLabels.back(),
                                     static_cast<int>(rowNumber),
                                     0,
                                     Qt::AlignTop);

        QString label = QString::fromStdString(definitions[i].label);
        if (!label.isEmpty()) {
            _definitionLabelLabels.push_back(
                new QLabel{definitions[i].label.c_str(), this});
            _definitionLabelLabels.back()->setWordWrap(true);
            _definitionLayout->addWidget(_definitionLabelLabels.back(),
                                         static_cast<int>(rowNumber++),
                                         1,
                                         Qt::AlignTop);
        }

        _definitionLabels.push_back(
            new QLabel{definitions[i].definitionContent.c_str(), this});
        _definitionLabels.back()->setWordWrap(true);
        _definitionLabels.back()->setTextInteractionFlags(
            Qt::TextSelectableByMouse);
        _definitionLayout->addWidget(_definitionLabels.back(),
                                     static_cast<int>(rowNumber++),
                                     1,
                                     Qt::AlignTop);

        for (size_t j = 0; j < definitions[i].examples.size(); j++) {
            QString exampleText;
            switch (Settings::getSettings()
                        ->value("characterOptions",
                                QVariant::fromValue(
                                    EntryCharactersOptions::PREFER_TRADITIONAL))
                        .value<EntryCharactersOptions>()) {
            case EntryCharactersOptions::ONLY_SIMPLIFIED:
                exampleText = definitions[i].examples[j].getSimplified().c_str();
                break;
            case EntryCharactersOptions::PREFER_SIMPLIFIED:
                exampleText = QString::fromStdString(
                                  definitions[i].examples[j].getSimplified())
                              + "<br>"
                              + QString::fromStdString(
                                  definitions[i].examples[j].getTraditional());
                break;
            case EntryCharactersOptions::ONLY_TRADITIONAL:
                exampleText
                    = definitions[i].examples[j].getTraditional().c_str();
                break;
            case EntryCharactersOptions::PREFER_TRADITIONAL:
                exampleText = QString::fromStdString(
                                  definitions[i].examples[j].getTraditional())
                              + "<br>"
                              + QString::fromStdString(
                                  definitions[i].examples[j].getSimplified());
                break;
            }

            _exampleLabels.push_back(
                new QLabel{"<ul style=\"list-style-type:circle;\"><li>"
                               + exampleText + "</li></ul>",
                           this});
            _exampleLabels.back()->setContentsMargins(0, 0, 0, 0);
            _exampleLabels.back()->setWordWrap(true);
            _exampleLabels.back()->setTextInteractionFlags(
                Qt::TextSelectableByMouse);
            _definitionLayout->addWidget(_exampleLabels.back(),
                                         static_cast<int>(rowNumber++),
                                         1,
                                         Qt::AlignTop);

            CantoneseOptions cantoneseOptions
                = Settings::getSettings()
                      ->value("Preview/cantonesePronunciationOptions",
                              QVariant::fromValue(
                                  CantoneseOptions::RAW_JYUTPING))
                      .value<CantoneseOptions>();

            MandarinOptions mandarinOptions
                = Settings::getSettings()
                      ->value("Preview/mandarinPronunciationOptions",
                              QVariant::fromValue(
                                  MandarinOptions::PRETTY_PINYIN))
                      .value<MandarinOptions>();

            Example example = definitions[i].examples[j];

            QString characters = QString::fromStdString(
                definitions[i].examples[j].getTraditional());
            QString cantonese = QString::fromStdString(
                                    example.getCantonesePhonetic(
                                        cantoneseOptions))
                                    .trimmed();
            QString cantoneseSpeechText
                = QString::fromStdString(example.getCantonesePhonetic(
                                             CantoneseOptions::RAW_JYUTPING))
                      .trimmed();
            QString mandarin = QString::fromStdString(
                                   example.getMandarinPhonetic(mandarinOptions))
                                   .trimmed();
            QString mandarinSpeechText
                = QString::fromStdString(example.getMandarinPhonetic(
                                             MandarinOptions::NUMBERED_PINYIN))
                      .trimmed();

            QString *primaryText = nullptr;
            QString *secondaryText = nullptr;

            switch (Settings::getSettings()
                        ->value("Preview/phoneticOptions",
                                QVariant::fromValue(
                                    EntryPhoneticOptions::PREFER_CANTONESE))
                        .value<EntryPhoneticOptions>()) {
            case EntryPhoneticOptions::ONLY_CANTONESE:
                primaryText = &cantonese;
                break;
            case EntryPhoneticOptions::PREFER_CANTONESE:
                primaryText = &cantonese;
                secondaryText = &mandarin;
                break;
            case EntryPhoneticOptions::ONLY_MANDARIN:
                primaryText = &mandarin;
                break;
            case EntryPhoneticOptions::PREFER_MANDARIN:
                primaryText = &mandarin;
                secondaryText = &cantonese;
                break;
            }

            if (primaryText && !(*primaryText).isEmpty()) {
                // Don't use the "list-style-type:none;" stylesheet here; for some
                // reason it changes all double-spaces (e.g. "  ") to single spaces
                _examplePronunciationLabels.push_back(new QLabel{this});
                _examplePronunciationLabels.back()->setContentsMargins(0, 0, 0, 0);
                _examplePronunciationLabels.back()->setWordWrap(true);
                _examplePronunciationLabels.back()->setTextInteractionFlags(
                    Qt::TextSelectableByMouse | Qt::LinksAccessibleByMouse);
                _examplePronunciationLabels.back()->setFocusPolicy(Qt::NoFocus);
                _examplePronunciationLabels.back()->setProperty("pronunciation",
                                                                *primaryText);
                if (primaryText == &cantonese) {
                    connect(_examplePronunciationLabels.back(),
                            &QLabel::linkActivated,
                            this,
                            [this, cantoneseSpeechText, characters]() {
                                speakCantonese(cantoneseSpeechText, characters);
                            });
                } else if (primaryText == &mandarin) {
                    connect(_examplePronunciationLabels.back(),
                            &QLabel::linkActivated,
                            this,
                            [this, mandarinSpeechText, characters]() {
                                speakMandarin(mandarinSpeechText, characters);
                            });
                }

                _definitionLayout->addWidget(_examplePronunciationLabels.back(),
                                             static_cast<int>(rowNumber++),
                                             1,
                                             Qt::AlignTop);
            }
            if (secondaryText && !(*secondaryText).isEmpty()) {
                // Don't use the "list-style-type:none;" stylesheet here; for some
                // reason it changes all double-spaces (e.g. "  ") to single spaces
                _examplePronunciationLabels.push_back(new QLabel{this});
                _examplePronunciationLabels.back()->setContentsMargins(0,
                                                                       0,
                                                                       0,
                                                                       0);
                _examplePronunciationLabels.back()->setWordWrap(true);
                _examplePronunciationLabels.back()->setTextInteractionFlags(
                    Qt::TextSelectableByMouse | Qt::LinksAccessibleByMouse);
                _examplePronunciationLabels.back()->setFocusPolicy(Qt::NoFocus);
                _examplePronunciationLabels.back()->setProperty("pronunciation",
                                                                *secondaryText);
                if (secondaryText == &cantonese) {
                    connect(_examplePronunciationLabels.back(),
                            &QLabel::linkActivated,
                            this,
                            [this, cantoneseSpeechText, characters]() {
                                speakCantonese(cantoneseSpeechText, characters);
                            });
                } else if (secondaryText == &mandarin) {
                    connect(_examplePronunciationLabels.back(),
                            &QLabel::linkActivated,
                            this,
                            [this, mandarinSpeechText, characters]() {
                                speakMandarin(mandarinSpeechText, characters);
                            });
                }

                _definitionLayout->addWidget(_examplePronunciationLabels.back(),
                                             static_cast<int>(rowNumber++),
                                             1,
                                             Qt::AlignTop);
            }

            auto sets = definitions[i].examples[j].getTranslationSets();
            if (!sets.empty()) {
                auto set = sets[0].getTranslations();
                if (!set.empty()) {
                    QString translation = QString::fromStdString(set[0].content);
                    _exampleTranslationLabels.push_back(
                        new QLabel{"<ul style=\"list-style-type:none;\"><li>"
                                       + translation + "</li></ul>",
                                   this});
                    _exampleTranslationLabels.back()->setWordWrap(true);
                    _exampleTranslationLabels.back()->setTextInteractionFlags(
                        Qt::TextSelectableByMouse);
                    _definitionLayout->addWidget(_exampleTranslationLabels.back(),
                                                 static_cast<int>(rowNumber++),
                                                 1,
                                                 Qt::AlignTop);
                }
            }
        }

        // This label adds space between definitions in the definition card.
        _spaceLabels.push_back(new QLabel{" "});
        _spaceLabels.back()->setMaximumHeight(4);
        _definitionLayout->addWidget(_spaceLabels.back(),
                                     static_cast<int>(rowNumber++),
                                     1,
                                     Qt::AlignTop);
    }

    // This label adds a bit of space at the end of the definition card.
    _spaceLabels.push_back(new QLabel{" "});
    _spaceLabels.back()->setMaximumHeight(6);
    _definitionLayout->addWidget(_spaceLabels.back(),
                                 static_cast<int>(rowNumber++),
                                 1,
                                 Qt::AlignTop);

    setStyle(Utils::isDarkMode());
}

void DefinitionContentWidget::setStyle(bool use_dark)
{
    QColor textColour = use_dark ? QColor{Utils::LABEL_TEXT_COLOUR_DARK_R,
                                          Utils::LABEL_TEXT_COLOUR_DARK_G,
                                          Utils::LABEL_TEXT_COLOUR_DARK_B}
                                 : QColor{Utils::LABEL_TEXT_COLOUR_LIGHT_R,
                                          Utils::LABEL_TEXT_COLOUR_LIGHT_R,
                                          Utils::LABEL_TEXT_COLOUR_LIGHT_R};
    int interfaceSize = static_cast<int>(
        _settings
            ->value("Interface/size",
                    QVariant::fromValue(Settings::InterfaceSize::NORMAL))
            .value<Settings::InterfaceSize>());
    int bodyFontSize = Settings::bodyFontSize.at(
        static_cast<unsigned long>(interfaceSize - 1));
    int bodyFontSizeHan = Settings::bodyFontSizeHan.at(
        static_cast<unsigned long>(interfaceSize - 1));

    QString definitionNumberStyleSheet = "QLabel { "
                                         "   color: %1; "
                                         "   font-size: %2px; "
                                         "}";
    for (const auto &label : _definitionNumberLabels) {
        label->setStyleSheet(
            definitionNumberStyleSheet.arg(textColour.name()).arg(bodyFontSize));
    }
    QString definitionLabelLabelStyleSheet = "QLabel { "
                                             "   color: %1; "
                                             "   font-size: %2px; "
                                             "   font-style: italic; "
                                             "   text-transform: lowercase; "
                                             "}";
    for (const auto &label : _definitionLabelLabels) {
        label->setStyleSheet(
            definitionLabelLabelStyleSheet.arg(textColour.name())
                .arg(bodyFontSize));
    }
    QString definitionLabelStyleSheet = "QLabel { "
                                        "   font-size: %2px; "
                                        "}";
    for (const auto &label : _definitionLabels) {
        label->setStyleSheet(definitionLabelStyleSheet.arg(bodyFontSize));
    }

    QString exampleStyleSheet = "QLabel { "
                                "   font-size: %2px; "
                                "}";
    for (const auto &label : _exampleLabels) {
        label->setStyleSheet(exampleStyleSheet.arg(bodyFontSizeHan));
    }
    QString examplePronunciationStyleSheet = "QLabel { "
                                             "   color: %1; "
                                             "   font-size: %2px; "
                                             "   padding-left: 38px; "
                                             "   margin-left: 0px; "
                                             "} ";
    for (const auto &label : _examplePronunciationLabels) {
        label->setStyleSheet(
            examplePronunciationStyleSheet.arg(textColour.name())
                .arg(bodyFontSize));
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
    QString translationStyleSheet = "QLabel { "
                                    "   color: %1; "
                                    "   font-size: %2px; "
                                    "   font-style: italic; "
                                    "} ";
    for (const auto &label : _exampleTranslationLabels) {
        label->setStyleSheet(
            translationStyleSheet.arg(textColour.name()).arg(bodyFontSize));
    }

#ifdef Q_OS_WIN
    QFont font{"Microsoft YaHei"};
    font.setStyleHint(QFont::System, QFont::PreferAntialias);
    for (const auto &label : _definitionLabelLabels) {
        label->setFont(font);
    }
    for (const auto &label : _definitionLabels) {
        label->setFont(font);
    }
    for (const auto &label : _exampleLabels) {
        label->setFont(font);
    }
    for (const auto &label : _exampleTranslationLabels) {
        label->setFont(font);
    }
#endif
}

void DefinitionContentWidget::cleanupLabels()
{
    for (const auto &label : _definitionNumberLabels) {
        _definitionLayout->removeWidget(label);
        delete label;
    }
    _definitionNumberLabels.clear();

    for (const auto &label : _definitionLabelLabels) {
        _definitionLayout->removeWidget(label);
        delete label;
    }
    _definitionLabelLabels.clear();

    for (const auto &label : _definitionLabels) {
        _definitionLayout->removeWidget(label);
        delete label;
    }
    _definitionLabels.clear();

    for (const auto &label : _exampleLabels) {
        _definitionLayout->removeWidget(label);
        delete label;
    }
    _exampleLabels.clear();

    for (const auto &label : _spaceLabels) {
        _definitionLayout->removeWidget(label);
        delete label;
    }
    _spaceLabels.clear();
}

void DefinitionContentWidget::speakCantonese(const QString &jyutping,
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

void DefinitionContentWidget::speakMandarin(const QString &pinyin,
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

void DefinitionContentWidget::showError(const QString &reason,
                                        const QString &description)
{
    _message = new EntrySpeakErrorDialog{reason, description, this};
    _message->exec();
}

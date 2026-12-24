#ifndef DEFINITIONCONTENTWIDGET_H
#define DEFINITIONCONTENTWIDGET_H

#include "logic/entry/definitionsset.h"
#include "logic/entry/entryspeaker.h"

#include <QSettings>
#include <QWidget>

#include <span>

class DefinitionsSet;
class EntrySpeakErrorDialog;

class QEvent;
class QGridLayout;
class QLabel;

// The DefinitionContentWidget shows all the definitions
// It contains a collection of QLabels, one for each definition
// and its associated "number" (i.e. first definition, second definition, etc.)
// It also displays examples associated with each definition.

class DefinitionContentWidget : public QWidget
{
public:
    explicit DefinitionContentWidget(QWidget *parent = nullptr);
    ~DefinitionContentWidget() override;

    void changeEvent(QEvent *event) override;

    void setDefinitions(std::span<const Definition::Definition> definitions);

private:
    void setStyle(bool use_dark);

    void cleanupLabels();

    void speakCantonese(const QString &jyutping, const QString &characters);
    void speakMandarin(const QString &pinyin, const QString &characters);
    void showError(const QString &reason, const QString &message);

    bool _paletteRecentlyChanged = false;

    std::unique_ptr<QSettings> _settings;
    std::unique_ptr<EntrySpeaker> _speaker;

    QGridLayout *_definitionLayout;
    std::vector<QLabel *> _definitionNumberLabels;
    std::vector<QLabel *> _definitionLabelLabels;
    std::vector<QLabel *> _definitionLabels;
    std::vector<QLabel *> _exampleLabels;
    std::vector<QLabel *> _examplePronunciationLabels;
    std::vector<QLabel *> _exampleTranslationLabels;
    std::vector<QLabel *> _spaceLabels;

    EntrySpeakErrorDialog *_message;
};

#endif // DEFINITIONCONTENTWIDGET_H

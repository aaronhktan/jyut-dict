//
//  DefinitionCard.swift
//  CantoneseDictionary
//
//  Created by Aaron on 2026-09-26.
//

import AVFoundation
import Intents
import SwiftUI
import os

struct DefinitionCard: View {
  @Environment(\.colorScheme) var colorScheme

  let set: DefinitionsSet
  var speakErrorState: Binding<SpeakErrorState>
  var player: Binding<BufferedSpeechPlayer>
  var showVoiceError: Binding<Bool>

  var body: some View {
    VStack(alignment: .leading) {
      Text("Definitions (\(set.source))")
        .foregroundStyle(.placeholder)
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, 12)
        .padding(.vertical, 12)
        .background(
          UnevenRoundedRectangle(topLeadingRadius: 15, topTrailingRadius: 15)
            .fill(
              (colorScheme == .dark)
                ? AnyShapeStyle(.quaternary) : AnyShapeStyle(.gray.opacity(0.1))
            )
        )
        .onTapGesture {
          #if os(iOS)
            // Makes deselecting text possible
            UIApplication.shared.sendAction(
              #selector(UIResponder.resignFirstResponder), to: nil, from: nil, for: nil)
          #endif
        }
      VStack(alignment: .leading) {
        ForEach(
          set.definitions.enumerated(),
          id: \.element.self
        ) { index, definition in
          HStack(alignment: .top, spacing: 5) {
            Text("\(index + 1)")
              .foregroundStyle(.placeholder)
              .frame(width: 20)

            DefinitionView(
              definition: definition,
              speakErrorState: speakErrorState,
              player: player,
              showVoiceError: showVoiceError,
            )
          }
        }
      }
      .padding(.top, 3)
      .padding(.horizontal, 12)
      .padding(.bottom)
    }
    .background {
      RoundedRectangle(cornerRadius: 15)
        .fill(
          (colorScheme == .dark) ? AnyShapeStyle(.quaternary) : AnyShapeStyle(.gray.opacity(0.1))
        )
        .onTapGesture {
          // Makes deselecting text possible
          #if os(iOS)
            UIApplication.shared.sendAction(
              #selector(UIResponder.resignFirstResponder), to: nil, from: nil, for: nil)
          #endif
        }
    }
    .padding(.horizontal)
  }
}

private struct DefinitionView: View {
  let definition: Definition
  var speakErrorState: Binding<SpeakErrorState>
  var player: Binding<BufferedSpeechPlayer>
  var showVoiceError: Binding<Bool>

  var body: some View {
    VStack(alignment: .leading) {
      if !definition.label.isEmpty {
        Text(definition.label)
          .fixedSize(horizontal: false, vertical: true)
          .foregroundStyle(.placeholder)
      }
      Text(definition.definitionContent)
        .fixedSize(horizontal: false, vertical: true)
        .textSelection(.enabled)

      ForEach(definition.examples, id: \.id) { example in
        ExampleView(
          example: example,
          speakErrorState: speakErrorState,
          player: player,
          showVoiceError: showVoiceError,
        )
      }
    }
  }
}

private struct ExampleView: View {
  @Environment(Settings.self) private var settings

  let example: Example
  var speakErrorState: Binding<SpeakErrorState>
  var player: Binding<BufferedSpeechPlayer>
  var showVoiceError: Binding<Bool>

  var body: some View {
    HStack(alignment: .top, spacing: 5) {
      Text("◦")
        .foregroundStyle(.placeholder)
        .frame(width: 10, alignment: .leading)
        .padding(.leading, 10)

      VStack(alignment: .leading) {
        characterDisplay()
        pronunicationDisplay()

        ForEach(example.getTranslationSets(), id: \.id) { translationSet in
          if let first = translationSet.translations.first {
            Text(first.content)
              .fixedSize(horizontal: false, vertical: true)
              .textSelection(.enabled)
          }
        }
      }
    }
  }
}

extension ExampleView {
  @ViewBuilder
  private func characterDisplay() -> some View {
    switch settings.entryCharactersOptions {
    case .onlyTraditional:
      Text(example.traditional)
        .fixedSize(horizontal: false, vertical: true)
        .textSelection(.enabled)
    case .onlySimplified:
      Text(example.simplified)
        .fixedSize(horizontal: false, vertical: true)
        .textSelection(.enabled)
    case .preferTraditional:
      Text(example.traditional)
        .fixedSize(horizontal: false, vertical: true)
        .textSelection(.enabled)
      Text(example.simplified)
        .fixedSize(horizontal: false, vertical: true)
        .textSelection(.enabled)
    case .preferSimplified:
      Text(example.simplified)
        .fixedSize(horizontal: false, vertical: true)
        .textSelection(.enabled)
      Text(example.traditional)
        .fixedSize(horizontal: false, vertical: true)
        .textSelection(.enabled)
    }
  }

  private func getCantoneseWords() -> Result<String, SpeakErrorState> {
    var words =
      example.getPhonetic(
        options: .onlyCantonese, cantoneseOptions: .rawJyutping)
    if words.isEmpty {
      words = example.traditional
    }
    guard !words.isEmpty else {
      logger.error("Nothing could be pronounced in Cantonese for example \(example.traditional)")
      return .failure(SpeakErrorState(showAlert: true, error: "No words were found to pronounce!"))
    }

    return .success(words)
  }

  private func speakCantonese() {
    let result = getCantoneseWords()
    if case .failure(let error) = result {
      speakErrorState.wrappedValue = error
      return
    }
    let utterance = AVSpeechUtterance(string: try! result.get())

    var voice = AVSpeechSynthesisVoice(identifier: "com.apple.voice.compact.zh-HK.Sinji")
    if voice == nil {
      for v in AVSpeechSynthesisVoice.speechVoices() {
        if v.language == "yue-HK" {
          voice = v
          break
        }
      }
    }
    guard let voice else {
      speakErrorState.wrappedValue = SpeakErrorState(
        showAlert: true, error: "Couldn't load a Cantonese voice!")
      logger.error("No Cantonese voice could be found!")
      return
    }
    utterance.voice = voice

    Task {
      await player.wrappedValue.setupAudioSession()
      await player.wrappedValue.speak(utterance)
    }
  }

  private func getMandarinWords() -> Result<String, SpeakErrorState> {
    var words =
      example.getPhonetic(
        options: .onlyMandarin, mandarinOptions: .rawPinyinWithV)
    if words.isEmpty {
      words = example.traditional
    }
    guard !words.isEmpty else {
      logger.error(
        "Nothing could be pronounced in Mandarin for example \(example.traditional)")
      return .failure(SpeakErrorState(showAlert: true, error: "No words were found to pronounce!"))
    }
    return .success(words)
  }

  private func speakMandarin() {
    let result = getMandarinWords()
    if case .failure(let error) = result {
      speakErrorState.wrappedValue = error
      return
    }
    let utterance = AVSpeechUtterance(string: try! result.get())

    var voice: AVSpeechSynthesisVoice? = nil
    for v in AVSpeechSynthesisVoice.speechVoices() {
      if v.identifier == "com.apple.voice.compact.zh-TW.Meijia" {
        voice = v
        break
      }
      if v.language == "zh-TW", !v.identifier.contains("eloquence") {
        voice = v
      }
    }
    if voice == nil {
      for v in AVSpeechSynthesisVoice.speechVoices() {
        if v.language == "zh-CN", !v.identifier.contains("eloquence") {
          voice = v
          break
        }
      }
    }
    guard let voice else {
      speakErrorState.wrappedValue = SpeakErrorState(
        showAlert: true, error: "Couldn't load a Mandarin voice!")
      logger.error("No Mandarin voice could be found!")
      return
    }
    utterance.voice = voice

    if #unavailable(iOS 27) {
      INPreferences.requestSiriAuthorization { status in
        if status == .authorized {
          if ["zh-HK", "yue-CN"].contains(INPreferences.siriLanguageCode()) {
            showVoiceError.wrappedValue = true
            return
          }
        }

        Task {
          await player.wrappedValue.setupAudioSession()
          await player.wrappedValue.speak(utterance)
        }
      }
    } else {
      Task {
        await player.wrappedValue.setupAudioSession()
        await player.wrappedValue.speak(utterance)
      }
    }
  }

  @ViewBuilder
  private func pronunicationDisplay() -> some View {
    switch settings.previewPhoneticOptions {
    case .onlyCantonese:
      cantonesePronunicationDisplay()
    case .onlyMandarin:
      mandarinPronunicationDisplay()
    case .preferCantonese:
      cantonesePronunicationDisplay()
      mandarinPronunicationDisplay()
    case .preferMandarin:
      mandarinPronunicationDisplay()
      cantonesePronunicationDisplay()
    }
  }

  @ViewBuilder
  private func cantonesePronunicationDisplay() -> some View {
    switch settings.previewCantonesePhoneticOptions {
    case .rawJyutping:
      if !example.jyutping.isEmpty {
        Text("\(Image(systemName: "speaker.wave.2")) \(example.jyutping)")
          .fixedSize(horizontal: false, vertical: true)
          .foregroundStyle(.placeholder)
          .textSelection(.enabled)
          .onTapGesture {
            speakCantonese()
          }
      }
    case .prettyYale:
      if !example.jyutping.isEmpty {
        Text(
          "\(Image(systemName: "speaker.wave.2")) \(example.getPhonetic(options: .onlyCantonese, cantoneseOptions: .prettyYale,mandarinOptions: .prettyPinyin))"
        )
        .fixedSize(horizontal: false, vertical: true)
        .foregroundStyle(.placeholder)
        .textSelection(.enabled)
        .onTapGesture {
          speakCantonese()
        }
      }
    case .cantoneseIPA:
      if !example.jyutping.isEmpty {
        Text(
          "\(Image(systemName: "speaker.wave.2")) \(example.getPhonetic(options: .onlyCantonese, cantoneseOptions: .cantoneseIPA,mandarinOptions: .prettyPinyin))"
        )
        .fixedSize(horizontal: false, vertical: true)
        .foregroundStyle(.placeholder)
        .textSelection(.enabled)
        .onTapGesture {
          speakCantonese()
        }
      }
    default:
      EmptyView()
    }
  }

  @ViewBuilder
  private func mandarinPronunicationDisplay() -> some View {
    switch settings.previewMandarinPhoneticOptions {
    case .prettyPinyin:
      if !example.pinyin.isEmpty {
        Text(
          "\(Image(systemName: "speaker.wave.2")) \(example.getPhonetic(options: .onlyMandarin, cantoneseOptions: .rawJyutping,mandarinOptions: .prettyPinyin))"
        )
        .fixedSize(horizontal: false, vertical: true)
        .foregroundStyle(.placeholder)
        .textSelection(.enabled)
        .onTapGesture {
          speakMandarin()
        }
      }
    case .numberedPinyin:
      if !example.pinyin.isEmpty {
        Text("\(Image(systemName: "speaker.wave.2")) \(example.pinyin)")
          .fixedSize(horizontal: false, vertical: true)
          .foregroundStyle(.placeholder)
          .textSelection(.enabled)
          .onTapGesture {
            speakMandarin()
          }
      }
    case .zhuyin:
      if !example.pinyin.isEmpty {
        Text(
          "\(Image(systemName: "speaker.wave.2")) \(example.getPhonetic(options: .onlyMandarin, cantoneseOptions: .rawJyutping, mandarinOptions: .zhuyin))"
        )
        .fixedSize(horizontal: false, vertical: true)
        .foregroundStyle(.placeholder)
        .textSelection(.enabled)
        .onTapGesture {
          speakMandarin()
        }
      }
    case .mandarinIPA:
      if !example.pinyin.isEmpty {
        Text(
          "\(Image(systemName: "speaker.wave.2")) \(example.getPhonetic(options: .onlyMandarin, cantoneseOptions: .rawJyutping,mandarinOptions: .mandarinIPA))"
        )
        .fixedSize(horizontal: false, vertical: true)
        .foregroundStyle(.placeholder)
        .textSelection(.enabled)
        .onTapGesture {
          speakMandarin()
        }
      }
    default:
      EmptyView()
    }
  }
}

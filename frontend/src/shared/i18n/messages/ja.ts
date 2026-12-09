import type { TranslationSchema } from "./vi";

export const jaMessages: TranslationSchema = {
  nav: {
    inbox: "受信トレイ",
    queue: "要対応",
    orders: "注文",
    agent: "エージェント",
    channels: "チャネル",
    policy: "自動応答",
    knowledge: "ナレッジ",
    learning: "学習候補",
    shadow: "シャドウ評価",
    trace: "トレース",
  },
  topbar: {
    online: "オンライン",
    reconnecting: "再接続中…",
    logout: "ログアウト",
    uiLanguage: "表示言語",
  },
  inbox: {
    localeAuto: "自動",
    localeOverrideLabel: "会話の言語",
    localePinnedTitle: "担当者が手動固定",
    localeDetectedTitle: "自動検出された言語",
  },
};

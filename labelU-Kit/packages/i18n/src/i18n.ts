
import { initReactI18next } from 'react-i18next';
import i18n from 'i18next';
import LanguageDetector from 'i18next-browser-languagedetector';

import { resources } from './locales';

i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources,
    fallbackLng: 'zh-CN',
    // 默认中文：只认用户显式选择（URL / cookie / localStorage），不跟随浏览器语言
    detection: {
      order: ['querystring', 'cookie', 'localStorage'],
    },
    interpolation: {
      escapeValue: false,
    },
  });

export { i18n };
export * from 'react-i18next'

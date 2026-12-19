// Word-by-word recitation: tap an Arabic word, hear that word.
//
// The audio files are free public files (audio.qurancdn.com/wbw/SSS_AAA_WWW.mp3).
// Catch: the file number is NOT always the word's position, because pause signs
// take up a number. So a small lookup table (public/wbw/<surah>.json, one file per
// surah, loaded only when needed) lists the real file number of every word.
// If the number of words on screen does not match the table for an ayah, word
// tapping is simply switched off for that ayah. It can never play the wrong word.
import { useSyncExternalStore } from 'react';

const CDN = 'https://audio.qurancdn.com/wbw/';

function pad3(n) {
  return String(n).padStart(3, '0');
}

export function wordAudioUrl(surahId, ayahNumber, fileNumber) {
  return `${CDN}${pad3(surahId)}_${pad3(ayahNumber)}_${pad3(fileNumber)}.mp3`;
}

// Splits an ayah into words. A "word" here is a piece of text that contains a real
// letter; stand-alone pause or verse-end signs are glued onto the word before them.
const LETTER = /[\u0621-\u064A\u0671-\u06D3\u06FA-\u06FF]/;

export function splitWords(text) {
  const words = [];
  let pending = '';
  for (const token of (text || '').trim().split(/\s+/)) {
    if (!token) continue;
    if (LETTER.test(token)) {
      words.push(pending + token);
      pending = '';
    } else if (words.length) {
      words[words.length - 1] += ` ${token}`;
    } else {
      pending += `${token} `;
    }
  }
  return words;
}

// ---- lookup tables (one small file per surah, cached) ----
const tables = new Map();

export function loadWordTable(surahId) {
  if (!tables.has(surahId)) {
    const promise = fetch(`/wbw/${surahId}.json`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => (Array.isArray(data) ? data : null))
      .catch(() => null)
      .then((data) => {
        if (!data) tables.delete(surahId); // try again next time
        return data;
      });
    tables.set(surahId, promise);
  }
  return tables.get(surahId);
}

// ---- the "Tap any word to hear it" switch (remembered in this browser) ----
const KEY = 'wordTap';
const listeners = new Set();

function readSetting() {
  try {
    return localStorage.getItem(KEY) !== 'off';
  } catch {
    return true;
  }
}

let wordTapOn = readSetting();

export function setWordTap(on) {
  wordTapOn = on;
  try {
    localStorage.setItem(KEY, on ? 'on' : 'off');
  } catch {
    /* private mode: the choice just lasts until the page closes */
  }
  listeners.forEach((l) => l());
}

function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useWordTap() {
  return useSyncExternalStore(subscribe, () => wordTapOn, () => true);
}

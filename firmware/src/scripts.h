// Offline CW practice / POTA-SOTA exchange guides (from the project brief). Guidance, not mandatory wording.
// (CALL) and (RST) are placeholders. Nothing here keys the radio.
#pragma once
#include <Arduino.h>

struct Step { const char *who; const char *msg; };
struct Script { const char *title; const Step *steps; int n; };

static const Step PCHASE[] = {
  {"HEAR", "CQ POTA DE (CALL) K"},
  {"YOU: your call once", "N0CALL"},
  {"HEAR", "N0CALL UR (RST) BK"},
  {"YOU", "BK UR (RST) (ST) (ST) BK"},
  {"HEAR", "BK TU 73"},
  {"YOU (optional)", "73"}};
static const Step SCHASE[] = {
  {"HEAR", "CQ SOTA DE (CALL) K"},
  {"YOU: your call once", "N0CALL"},
  {"HEAR", "N0CALL UR (RST) BK"},
  {"YOU", "BK UR (RST) TU BK"},
  {"HEAR", "TU 73"},
  {"YOU (optional)", "73"}};
static const Step FIXUP[] = {
  {"say again", "AGN?"},
  {"say your report again", "RST AGN?"},
  {"your call is?", "UR CALL?"},
  {"please slow down", "PSE QRS"},
  {"who is calling me?", "QRZ?"},
  {"got it, roger", "RR"},
  {"back to you (break)", "BK"}};
static const Step RSTREP[] = {
  {"R=read 1-5 S=strength 1-9 T=tone", "RST"},
  {"loud and clear: R5 S9 T9", "599"},
  {"good: R5 S7 T9", "579"},
  {"fair: R5 S5 T9", "559"},
  {"weak, hard to copy: R3 S3 T9", "339"},
  {"cut numbers (N = 9)", "5NN"},
  {"ask for your report", "UR RST?"}};
static const Step QCODES[] = {
  {"slow down / speed up", "QRS QRQ"},
  {"who is calling?", "QRZ?"},
  {"my location is", "QTH"},
  {"I confirm", "QSL"},
  {"fading", "QSB"},
  {"interference / static", "QRM QRN"},
  {"low power", "QRP"},
  {"changing frequency", "QSY"}};
static const Step SHORT[] = {
  {"thank you", "TU"},
  {"best regards / QRP", "73 72"},
  {"your / signal report", "UR RST"},
  {"599 in cut numbers", "5NN"},
  {"good morning / evening", "GM GE"},
  {"good afternoon", "GA"},
  {"fine business (great)", "FB"},
  {"old man (friend)", "OM"}};
static const Step ACT[] = {
  {"YOU", "CQ POTA DE N0CALL K"},
  {"HEAR", "(CALL)"},
  {"YOU", "(CALL) UR (RST) GA BK"},
  {"HEAR", "BK UR (RST) BK"},
  {"YOU", "BK TU 73 DE N0CALL"}};

#define SCRIPT(t, a) {t, a, (int)(sizeof(a) / sizeof(a[0]))}
static const Script SCRIPTS[] = {
  SCRIPT("POTA CHASE", PCHASE), SCRIPT("SOTA CHASE", SCHASE), SCRIPT("MISSED IT?", FIXUP),
  SCRIPT("RST REPORT", RSTREP),
  SCRIPT("Q CODES", QCODES), SCRIPT("SHORTHAND", SHORT), SCRIPT("POTA ACTIVATE", ACT)};
static const int NSCRIPTS = (int)(sizeof(SCRIPTS) / sizeof(SCRIPTS[0]));

static const char *morseOf(char c) {
  static const char *const L[26] = {".-", "-...", "-.-.", "-..", ".", "..-.", "--.", "....", "..", ".---", "-.-", ".-..", "--",
                                    "-.", "---", ".--.", "--.-", ".-.", "...", "-", "..-", "...-", ".--", "-..-", "-.--", "--.."};
  static const char *const D[10] = {"-----", ".----", "..---", "...--", "....-", ".....", "-....", "--...", "---..", "----."};
  if (c >= 'A' && c <= 'Z') return L[c - 'A'];
  if (c >= '0' && c <= '9') return D[c - '0'];
  if (c == '?') return "..--..";
  if (c == '/') return "-..-.";
  return nullptr;
}

# Własny serwer modelu dla reżysera rozmowy / Your own model server

[English below](#english)

Reżyser rozmowy może działać na Twoim serwerze przez adres zgodny z OpenAI (Ollama, vLLM, LM Studio i podobne).
Głos i rozpoznawanie mowy działają nadal na serwerze XBPM.

## Ollama

1. Zainstaluj Ollamę na komputerze z kartą graficzną i pobierz model, np. `ollama pull qwen3:30b`. Model 35B
   w kwantyzacji 4-bit potrzebuje ponad 20 GB pamięci kart.
2. API Ollamy **nie ma logowania**. Zostaw je na `127.0.0.1` (domyślnie). Nie wystawiaj portu 11434 do sieci ani
   do Internetu (`OLLAMA_HOST=0.0.0.0` tylko za zaporą, która wpuszcza wyłącznie serwer XBPM).
3. Gdy XBPM działa na innym komputerze, połącz je tunelem SSH (uruchom na serwerze XBPM):

       ssh -N -L 11434:127.0.0.1:11434 uzytkownik@serwer-modelu

4. W XBPM w ustawieniach wykonawców włącz API zgodne z OpenAI, adres `http://127.0.0.1:11434/v1`, i wpisz nazwę
   modelu.
5. W Ustawieniach, Dodatki, Talker, „Reżyser rozmowy”: wykonawca „API zgodne z OpenAI”, model i dla modeli
   myślących włącz „Bez myślenia modelu” (inaczej każda odpowiedź trwa dużo dłużej).

Sprawdzenie: `ollama ps` pokazuje załadowany model, `nvidia-smi` pamięć kart. `ollama stop <model>` ją zwalnia.
Usunięcie: `ollama rm <model>`.

Pierwsze pytanie po bezczynności ładuje model (kilkanaście sekund). Zmienna `OLLAMA_KEEP_ALIVE=30m` trzyma go
dłużej w pamięci.

<a id="english"></a>

## English

The conversation director can run on your own server through an OpenAI compatible address (Ollama, vLLM,
LM Studio and others). Speech and recognition still run on the XBPM server.

1. Install Ollama on a machine with a GPU and pull a model. A 35B model in 4-bit needs more than 20 GB of GPU memory.
2. The Ollama API **has no authentication**. Keep it on `127.0.0.1` (the default). Do not expose port 11434.
3. When XBPM runs elsewhere, use an SSH tunnel from the XBPM server:
   `ssh -N -L 11434:127.0.0.1:11434 user@model-server`
4. In XBPM runtime settings set the OpenAI compatible address `http://127.0.0.1:11434/v1` and the model name.
5. In Settings, Add-ons, Talker, “Conversation director”: choose the OpenAI compatible runtime and the model, and for
   thinking models turn on “Model thinking off”.

`ollama ps` shows loaded models, `ollama stop <model>` frees the memory, `ollama rm <model>` deletes a model.

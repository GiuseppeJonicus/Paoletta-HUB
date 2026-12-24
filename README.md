# Paoletta HUB
<p align="center">
  <a href="../../releases/latest">
    <img src="https://img.shields.io/badge/SCARICA_PAOLETTA_HUB-Windows_1.0.0-0078D4?style=for-the-badge&logo=windows&logoColor=white" alt="Scarica Paoletta HUB">
  </a>
</p>

<p align="center">
  <b>Download gratuito per Windows</b><br>
  Richiede Ollama e almeno un modello AI installato.
</p>

**Paoletta HUB** è un'applicazione desktop per Windows che permette di conversare con più personaggi AI attraverso modelli linguistici gestiti localmente da [Ollama](https://ollama.com/).

Diversamente da Ollama con Paoletta HUB ogni personaggio può avere un ruolo, una personalità, un'immagine e file di memoria dedicati oltre a un modello LLM specifico sempre intercambiabile in app.
 L'interfaccia è realizzata in **Python** con **PySide6**.

## Funzionalità

- Selezione dei modelli locali disponibili in Ollama.
- Creazione, modifica ed eliminazione di personaggi AI.
- Prompt e memoria separati per personaggio.
- Modifica della personalità direttamente dall'applicazione.
- Editors delle conversazioni diversificati per utente e personaggio per una lettura più comoda e semplice.
- Archivio delle conversazioni, con possibilità di aprirle, rinominarle ed eliminarle.
- Risposte visualizzate progressivamente e possibilità di interrompere la generazione.
- Immagini e avatar personalizzabili.
- Salvataggio dei dati personali nella cartella AppData dell'utente Windows.
- App creata per eseguire esclusivamente i modelli LLMs locali.
- Non si garantisce il funzionamento anche con modelli in Cloud.

## Personaggi iniziali d'esempio

| Personaggio | Ruolo |
| --- | --- |
| **Paoletta** | Compagna di conversazione |
| **Chiara** | Assistente Python e PySide6 |
| **Vittoria** | Specialista Rust |

I personaggi possono essere personalizzati o sostituiti dall'utente.

## Requisiti

- Un PC Windows compatibile con l'applicazione.
- [Ollama per Windows](https://ollama.com/download/windows), installato e in esecuzione.
- Almeno un modello linguistico scaricato in Ollama.

**Note particolari:** Paoletta HUB non include Ollama né i modelli AI. Le prestazioni dipendono dal modello scelto e dall'hardware disponibile. Si può solo confermare che l'applicazione provata su un sistema equipaggiato con un Ryzen 7 5800H con GPU integrata e 16 Gb di RAM, funziona velocemente con il modello AI  llama3.2:3b e un pò meno veloce (più che altro al primo input) con il modello qwen2.5-coder:7b. Come potrete visualizzare poi nelle vostre prove (l'app possiede un sistema che misura il tempo di risposta del BOT in tempo reale) qwen2.5 impiegherà a rispondere al primo input circa 30-40 sec e i successivi spaziano da 2 a 13 sec in base al tipo di domanda. Llama3.2 invece già al primo input risponde in 15 sec circa e ai successivi input risponde fra 2 e 7 sec.

## Installazione e primo avvio

1. Apri la sezione **Releases** di questo repository, la prima versione è già disponibile. Oppure fai click qui sotto:
<p align="center">
  <a href="../../releases/latest">
    <img src="https://img.shields.io/badge/SCARICA_PAOLETTA_HUB-Windows_1.0.0-0078D4?style=for-the-badge&logo=windows&logoColor=white" alt="Scarica Paoletta HUB">
  </a>
</p>   

2. Scarica l'archivio ZIP per Windows.
3. Estrai **l'intero contenuto** in una cartella a tua scelta.
4. Installa e avvia Ollama, se non lo hai già fatto.
5. Scarica almeno un modello, per esempio dal terminale:

   ```powershell
   ollama pull llama3.2:3b
   ```

6. Avvia `Paoletta.exe` dalla cartella estratta.
7. L'app si interfaccerà automaticamente con Ollama e ricercherà i modelli AI disponibili.
8. Seleziona un modello e un personaggio per iniziare.

Non è necessario installare Python per utilizzare la versione Windows compilata.

## Dove vengono salvati i dati

Paoletta HUB usa la cartella:

```text
%APPDATA%\Roaming\Paoletta HUB
```

Qui conserva configurazioni, prompt modificabili, memorie, immagini personali e conversazioni. I dati già presenti non vengono sovrascritti durante la copia iniziale delle risorse mancanti.

**Privacy:** prima di condividere un archivio o una segnalazione di errore, controlla che non contenga conversazioni o dati personali.

## Avvio dal codice sorgente

Per sviluppare o modificare l'applicazione servono Python e le dipendenze del progetto.

```powershell
python -m pip install PySide6 requests
python Paoletta.py
```

Occorre inoltre avere Ollama attivo con almeno un modello disponibile.

## Screenshot

![Interfaccia di Paoletta HUB](screenshots/schermata2.png)

## Stato del progetto

**Versione 1.0.0**

Paoletta HUB ha raggiunto la sua prima versione stabile per Windows.

Il programma è stato testato nelle sue funzionalità principali,
compresa la gestione dei personaggi, la comunicazione con Ollama
e il salvataggio delle conversazioni.

Il progetto continuerà a essere sviluppato con miglioramenti,
correzioni e nuove funzionalità.
## Autore

**Giuseppe Corsaro/JONICUS-Team-**

## Licenza

Paoletta HUB è distribuito sotto licenza MIT.

Copyright © 2026 Giuseppe Corsaro.

Consulta il file [LICENSE](LICENSE) per maggiori informazioni.

## Collegamenti utili

- [Ollama](https://ollama.com/)
- [Documentazione Ollama per Windows](https://docs.ollama.com/windows)

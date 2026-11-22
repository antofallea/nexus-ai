# NEXUS AI in italiano

NEXUS sceglie una configurazione di inferenza in base a qualità stimata, spesa, tempo di risposta e vincoli di esecuzione locale. Puoi provare l’interfaccia senza chiavi esterne.

## Avvio rapido

```bash
git clone https://github.com/antofallea/nexus-ai.git
cd nexus-ai
docker compose up -d --build
```

Apri [la console](http://127.0.0.1:8000). Premi **Run request** due volte sullo stesso calcolo. Al secondo invio, entro il tempo di validità della cache, dovresti vedere zero chiamate al modello. La demo usa regole aritmetiche e prezzi simulati. Per fermare lo stack usa `docker compose down`.

Per avviare un modello reale segui [la procedura CPU](../README.md#run-a-real-model-on-cpu). Il modello viene scaricato separatamente. La chiave da inserire nella console è quella locale generata nella shell. Per recuperarla in modo privato, interrompi il processo con Ctrl+C, consulta la variabile `NEXUS_API_KEY` nel tuo terminale e riavvia `nexus serve` nella stessa shell. Evita di condividere la chiave o schermate che la mostrano.

## Come interpretare il risultato

- **Route preview** mostra la scelta prima di eseguire il modello. Il cursore regola il punteggio minimo richiesto.
- **Routing controls** imposta costo e latenza stimati. Lascia attivo **Local only** per escludere i fornitori contrassegnati come cloud.
- **Use memory** abilita la lettura delle informazioni inserite esplicitamente con il [client Python](gateway.md). Chi condivide la stessa istanza condivide anche la memoria.
- **Swarm review** richiede tre chiamate allo stesso modello. Può aumentare i costi e produrre risposte peggiori.
- **Recent requests** mostra al massimo 100 richieste completate. I testi delle conversazioni sono esclusi da questo elenco.

Nel [rapporto tecnico](../paper/nexus-ai.pdf) la strategia automatica ha consumato meno token a scapito di due risposte corrette rispetto al contesto esteso. Il campione è piccolo. Prima dell’uso su dati reali, misura la qualità sui tuoi casi e leggi i [limiti operativi](../SECURITY.md).

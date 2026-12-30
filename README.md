# Sustav ranog upozorenja na računovodstvene rizike (SAD, UK, Francuska, Nizozemska)

Sustav čita godišnje izvještaje (10-K) američkih kompanija iz SEC EDGAR-a, računa forenzičke
pokazatelje i svakoj kompaniji-godini daje ocjenu rizika od 0 do 100 s objašnjenjem na hrvatskom.

## Što radi

1. `src/sec_fetch.py` preuzima XBRL podatke sa SEC-a (data.sec.gov) i sprema ih lokalno.
2. `src/annual.py` slaže godišnju tablicu "kako je prvi put objavljeno", s datumom objave.
   Tako test na povijesti koristi samo ono što je investitor tada stvarno mogao vidjeti.
3. `src/metrics.py` računa Beneish M-score, obračunske stavke, odnos novčanog toka i dobiti,
   Altman Z'', dane naplate i zaliha, rast prihoda, veličinu akvizicija, pokriće kamata,
   neto dug prema EBITDA, rizik refinanciranja kratkoročnog duga, a za SAD i promjenu tržišne
   vrijednosti te odnos duga i tržišne vrijednosti.
4. `src/score.py` pretvara pokazatelje u ocjenu 0 do 100. Težine i pragovi su prvi nacrt za Markovu doradu.
5. `src/signal_log.py` upisuje trenutne signale u dnevnik s lancem hasheva. Promjena ili brisanje
   bilo kojeg starog signala razbija lanac, pa dnevnik služi kao provjerljiva referenca.
6. `run.py` pokreće sve, testira na povijesnim slučajevima i piše izvještaj u `izvjestaji/`.

## Izvori podataka

| Tržište | Izvor | Modul |
| --- | --- | --- |
| SAD | SEC EDGAR (data.sec.gov), 10-K od 2009. | `src/sec_fetch.py`, `src/annual.py` |
| UK | FCA National Storage Mechanism, označeni izvještaji od 2021. | `src/fca.py` |
| Francuska | AMF info-financiere.gouv.fr, ESEF paketi od 2021. | `src/amf.py` |
| Nizozemska | AFM registar financijskog izvještavanja, ESEF paketi od 2021. | `src/afm.py` |
| Njemačka | Nema besplatnog strojnog izvora; čeka ESAP (srpanj 2027.) | - |

`src/xbrl_json.py` i `src/ixbrl.py` pretvaraju IFRS izvještaje (xBRL-JSON ili iXBRL) u ista polja kao za SAD,
pa `metrics.py` i `score.py` rade jednako za sva tržišta.

## Pokretanje

    pip install pandas numpy requests lxml
    python3 run.py              # SAD
    python3 run_region.py uk    # Ujedinjeno Kraljevstvo
    python3 run_region.py fr    # Francuska
    python3 run_region.py nl    # Nizozemska

    python3 analiza_ishoda.py   # SAD: što se dogodilo s tržišnom vrijednošću nakon signala

Bez dodatka pokretanje je probno: izvještaj i CSV se pišu, a dnevnik signala ostaje netaknut.
Službeno pokretanje, koje dopisuje trenutne signale u dnevnik, ide s `--log`
(npr. `python3 run.py --log`).

Popis kompanija je u `config/universe.csv` (skupine `case` = povijesni slučajevi, `control` = kontrolna skupina).

## Pravila dnevnika signala

- Dnevnik `signali/dnevnik_signala.jsonl` se nikad ne uređuje ručno, samo se dopisuje.
- Svaka promjena pravila ocjenjivanja dobiva novi broj modela (`MODEL_VERSION` u `src/signal_log.py`),
  pa se u dnevniku vidi koji je model dao koji signal.
- Zadnji hash lanca treba redovito objaviti negdje javno s datumom (npr. javni GitHub repozitorij),
  da kupac kasnije može provjeriti da signali nisu naknadno mijenjani.

## Poznata ograničenja

- Mali uzorak (7 manipulacija, 6 stečajeva, 51 kontrolna kompanija); težine su postavljene uz pogled na te slučajeve.
- Stečajeve hvata bolje od modela 0.3 (dug, kamate, likvidnost), ali ne sve: Bed Bath & Beyond i Big Lots
  i dalje prolaze ispod praga.
- Tržišna vrijednost za SAD je "public float" s naslovnice 10-K (vrijednost dionica izvan ruku insajdera,
  na kraju drugog kvartala), dakle stara oko pola godine. Za UK i EU tržišne vrijednosti još nema.
- Kontrolna skupina nije čista: dio "stabilnih" kompanija imao je stvarne slomove (Carvana, Plug Power,
  Boeing, ASOS, Alstom, Just Eat Takeaway). Postotak lažnih uzbuna zato je precijenjen; pravi test je
  kretanje cijene dionice nakon signala.
- Francuske kompanije prijavljuju "trošak neto duga" (kamate umanjene za prihod od gotovine), pa je pokriće
  kamata tamo nešto blaže nego kod drugih.
- Banke i osiguravatelji nisu pokriveni (drugačiji izvještaji).
- Altman Z'' daje lažne uzbune kod velikih kompanija s velikim otkupom dionica.
- Akvizicije iskrivljuju pokazatelje; sustav ih označava napomenom.
- UK i EU imaju povijest tek od 2021., pa su testovi tamo kratki.
- Neke kompanije koriste vlastite oznake (proširenja taksonomije); sustav popunjava praznine iz IFRS međuzbrojeva,
  ali dio pokazatelja ponekad nedostaje.
- Službeni izvještaji ponekad sadrže pogrešno označene brojke (npr. Engie 2025, operativni novčani tok);
  signal tada treba ručno provjeriti.

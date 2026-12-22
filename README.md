# Prototip 0.1: sustav ranog upozorenja na računovodstvene rizike (SAD)

Sustav čita godišnje izvještaje (10-K) američkih kompanija iz SEC EDGAR-a, računa forenzičke
pokazatelje i svakoj kompaniji-godini daje ocjenu rizika od 0 do 100 s objašnjenjem na hrvatskom.

## Što radi

1. `src/sec_fetch.py` preuzima XBRL podatke sa SEC-a (data.sec.gov) i sprema ih lokalno.
2. `src/annual.py` slaže godišnju tablicu "kako je prvi put objavljeno", s datumom objave.
   Tako test na povijesti koristi samo ono što je investitor tada stvarno mogao vidjeti.
3. `src/metrics.py` računa Beneish M-score, obračunske stavke, odnos novčanog toka i dobiti,
   Altman Z'', dane naplate i zaliha, rast prihoda i veličinu akvizicija.
4. `src/score.py` pretvara pokazatelje u ocjenu 0 do 100. Težine i pragovi su prvi nacrt za Markovu doradu.
5. `src/signal_log.py` upisuje trenutne signale u dnevnik s lancem hasheva. Promjena ili brisanje
   bilo kojeg starog signala razbija lanac, pa dnevnik služi kao provjerljiva referenca.
6. `run.py` pokreće sve, testira na povijesnim slučajevima i piše izvještaj u `izvjestaji/`.

## Pokretanje

    pip install pandas numpy requests
    python3 run.py

Popis kompanija je u `config/universe.csv` (skupine `case` = povijesni slučajevi, `control` = kontrolna skupina).

## Pravila dnevnika signala

- Dnevnik `signali/dnevnik_signala.jsonl` se nikad ne uređuje ručno, samo se dopisuje.
- Zadnji hash lanca treba redovito objaviti negdje javno s datumom (npr. javni GitHub repozitorij),
  da kupac kasnije može provjeriti da signali nisu naknadno mijenjani.

## Poznata ograničenja

- Mali uzorak (7 manipulacija, 6 stečajeva, 51 kontrolna kompanija); težine su postavljene uz pogled na te slučajeve.
- Stečajeve ne hvata dobro: za to trebaju tržišni podaci (cijena dionice, dug, kamatni troškovi).
- Banke i osiguravatelji nisu pokriveni (drugačiji izvještaji).
- Altman Z'' daje lažne uzbune kod velikih kompanija s velikim otkupom dionica.
- Akvizicije iskrivljuju pokazatelje; sustav ih označava napomenom.
- UK i EU (filings.xbrl.org, IFRS) dolaze u sljedećoj verziji.

# ADR 002 — ManiSkill para física, Godot para gêmeo
**Status:** adotada. **Alternativas:** Webots inicialmente previsto; usar apenas renderização do simulador.
**Decisão:** usar ManiSkill para interação robótica e compatibilidade com a política; espelhar estado e cena em Godot.
**Consequência:** visualização desacoplada e possibilidade de interface operacional; exige exportação de cena, transformação de coordenadas e sincronização. Não substitui validação física.

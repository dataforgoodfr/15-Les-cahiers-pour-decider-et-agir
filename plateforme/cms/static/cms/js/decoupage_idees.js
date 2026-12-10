/**
 * Interactions de l'atelier de découpage d'une contribution en idées (#291).
 *
 * - Sélection d'un passage dans `#texte-contribution` → alimentation du champ
 *   `#id_texte` du formulaire d'idée.
 * - Surlignage non destructif des extraits déjà découpés (cliquables pour
 *   naviguer vers l'idée correspondante).
 * - Compteur de caractères (`longueur`) en temps réel.
 * - Aide visuelle sur la cohérence `type_idee` / `pret_a_lemploi`.
 */
(function () {
    "use strict";

    const zoneSource = document.getElementById("texte-contribution");
    const champTexte = document.getElementById("id_texte");
    const champType = document.getElementById("id_type_idee");
    const champPret = document.getElementById("id_pret_a_lemploi");
    const compteur = document.getElementById("decoupage-compteur-longueur");
    const avertissementType = document.getElementById("decoupage-avertissement-type");
    const infoSelection = document.getElementById("decoupage-selection-info");
    const boutonUtiliser = document.getElementById("decoupage-utiliser-selection");
    const donneesEl = document.getElementById("decoupage-idees-donnees");

    let selectionCourante = "";

    /**
     * Nettoie un extrait sélectionné (recolle les retours à la ligne simples
     * issus de la mise en page tout en préservant les sauts de paragraphe).
     */
    function nettoyerExtrait(texte) {
        return texte.replace(/\r\n/g, "\n").trim();
    }

    /** Met à jour le compteur de caractères utiles (aligné sur `Idee.longueur`). */
    function majCompteur() {
        if (!champTexte || !compteur) {
            return;
        }
        const n = champTexte.value.trim().length;
        compteur.textContent = n + " caractère" + (n > 1 ? "s" : "");
    }

    /** Affiche un avertissement clair si `pret_a_lemploi` est coché sans `type_idee`. */
    function majCoherenceTypePret() {
        if (!champType || !champPret || !avertissementType) {
            return;
        }
        const sansType = !champType.value;
        avertissementType.hidden = !(sansType && champPret.checked);
    }

    /** Lit la sélection texte courante si elle se situe dans `#texte-contribution`. */
    function lireSelectionSource() {
        if (!zoneSource) {
            return "";
        }
        const selection = window.getSelection();
        if (!selection || selection.isCollapsed || selection.rangeCount === 0) {
            return "";
        }
        const range = selection.getRangeAt(0);
        if (!zoneSource.contains(range.commonAncestorContainer)) {
            return "";
        }
        return nettoyerExtrait(selection.toString());
    }

    function majSelection() {
        if (!infoSelection || !boutonUtiliser) {
            return;
        }
        const extrait = lireSelectionSource();
        if (extrait) {
            selectionCourante = extrait;
            const n = extrait.length;
            infoSelection.textContent =
                "Sélection prête (" + n + " caractère" + (n > 1 ? "s" : "") + ").";
            boutonUtiliser.disabled = false;
        } else if (!selectionCourante) {
            infoSelection.textContent = "Aucune sélection en cours.";
            boutonUtiliser.disabled = true;
        }
    }

    /**
     * Échappe les caractères spéciaux d'une expression régulière et tolère les
     * différences d'espaces/retours à la ligne entre l'extrait et le texte brut.
     */
    function motifPourExtrait(extrait) {
        const morceaux = extrait.trim().split(/\s+/).filter(Boolean);
        if (morceaux.length === 0) {
            return null;
        }
        const echappes = morceaux.map(function (m) {
            return m.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
        });
        return new RegExp(echappes.join("\\s+"));
    }

    /**
     * Surligne les extraits existants dans `#texte-contribution` sans jamais
     * recourir à `innerHTML` sur du texte utilisateur.
     */
    function surlignerExtraits() {
        if (!zoneSource || !donneesEl) {
            return;
        }
        let idees = [];
        try {
            idees = JSON.parse(donneesEl.textContent || "[]");
        } catch (_err) {
            return;
        }
        if (!idees.length) {
            return;
        }

        const texteBrut = zoneSource.textContent || "";
        const plages = [];

        idees.forEach(function (idee) {
            const motif = motifPourExtrait(idee.texte);
            if (!motif) {
                return;
            }
            const match = motif.exec(texteBrut);
            if (!match) {
                return;
            }
            plages.push({
                debut: match.index,
                fin: match.index + match[0].length,
                idee: idee,
            });
        });

        // Priorise l'idée active puis trie par position pour éviter les chevauchements.
        plages.sort(function (a, b) {
            if (a.debut !== b.debut) {
                return a.debut - b.debut;
            }
            return (b.idee.active ? 1 : 0) - (a.idee.active ? 1 : 0);
        });

        const retenues = [];
        let curseur = 0;
        plages.forEach(function (plage) {
            if (plage.debut >= curseur) {
                retenues.push(plage);
                curseur = plage.fin;
            }
        });

        if (!retenues.length) {
            return;
        }

        const fragment = document.createDocumentFragment();
        let pos = 0;
        retenues.forEach(function (plage) {
            if (plage.debut > pos) {
                fragment.appendChild(
                    document.createTextNode(texteBrut.slice(pos, plage.debut))
                );
            }
            const mark = document.createElement("mark");
            mark.className = "decoupage-extrait";
            if (plage.idee.active) {
                mark.classList.add("decoupage-extrait--actif");
            }
            mark.title =
                plage.idee.type_libelle + " — " + plage.idee.sous_theme;
            mark.textContent = texteBrut.slice(plage.debut, plage.fin);
            mark.addEventListener("click", function () {
                // Ne navigue pas si l'utilisateur est en train de sélectionner du texte.
                if (lireSelectionSource()) {
                    return;
                }
                window.location.href = plage.idee.url;
            });
            fragment.appendChild(mark);
            pos = plage.fin;
        });
        if (pos < texteBrut.length) {
            fragment.appendChild(document.createTextNode(texteBrut.slice(pos)));
        }

        zoneSource.textContent = "";
        zoneSource.appendChild(fragment);
    }

    if (zoneSource) {
        surlignerExtraits();
        zoneSource.addEventListener("mouseup", majSelection);
        zoneSource.addEventListener("keyup", majSelection);
        document.addEventListener("selectionchange", majSelection);
    }

    if (boutonUtiliser && champTexte) {
        boutonUtiliser.addEventListener("click", function () {
            if (!selectionCourante) {
                return;
            }
            champTexte.value = selectionCourante;
            majCompteur();
            champTexte.focus();
        });
    }

    if (champTexte) {
        champTexte.addEventListener("input", majCompteur);
        majCompteur();
    }

    if (champType && champPret) {
        champType.addEventListener("change", majCoherenceTypePret);
        champPret.addEventListener("change", majCoherenceTypePret);
        majCoherenceTypePret();
    }

    document
        .querySelectorAll("form[data-confirmation]")
        .forEach(function (formulaire) {
            formulaire.addEventListener("submit", function (event) {
                const message = formulaire.getAttribute("data-confirmation");
                if (message && !window.confirm(message)) {
                    event.preventDefault();
                }
            });
        });
})();

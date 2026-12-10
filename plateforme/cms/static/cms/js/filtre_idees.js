/**
 * Synchronise dynamiquement le filtre « Sous-thème » avec le filtre « Thème »
 * dans l'onglet Wagtail « Idées » (#233).
 *
 * Wagtail rafraîchit uniquement `#listing-results` en AJAX lors d'un changement
 * de filtre sans recréer le panneau `#filters-drilldown`. Ce script filtre les
 * `<option data-theme-id="...">` côté navigateur (en phase de capture afin que
 * la réinitialisation éventuelle d'un sous-thème incompatible soit prise en
 * compte avant l'envoi AJAX de Wagtail).
 */
(function () {
    "use strict";

    const catalogueParSelect = new WeakMap();
    let enCours = false;

    /** Sauvegarde la liste complète des options d'un `<select>` avant filtrage. */
    function obtenirCatalogue(selectSousTheme) {
        let catalogue = catalogueParSelect.get(selectSousTheme);
        if (!catalogue) {
            catalogue = Array.from(selectSousTheme.options).map(function (opt) {
                return {
                    value: opt.value,
                    text: opt.textContent,
                    themeId: opt.getAttribute("data-theme-id") || "",
                };
            });
            catalogueParSelect.set(selectSousTheme, catalogue);
        }
        return catalogue;
    }

    /** Restreint les options de `#id_sous_theme` au thème sélectionné dans `#id_theme`. */
    function synchroniserSousThemes(selectTheme) {
        if (enCours || !selectTheme || !selectTheme.form) {
            return;
        }
        const selectSousTheme = selectTheme.form.querySelector(
            'select[name="sous_theme"]'
        );
        if (!selectSousTheme) {
            return;
        }

        const catalogue = obtenirCatalogue(selectSousTheme);
        const themeId = selectTheme.value;
        const valeurActuelle = selectSousTheme.value;

        const filtrees = catalogue.filter(function (item) {
            if (!item.value) {
                return true; // Conserve toujours l'option vide « Tous les sous-thèmes ».
            }
            return !themeId || item.themeId === themeId;
        });

        // Évite toute réécriture DOM inutile si la liste affichée est déjà identique.
        const valeursActuelles = Array.from(selectSousTheme.options).map(
            function (opt) {
                return opt.value;
            }
        );
        const valeursCibles = filtrees.map(function (item) {
            return item.value;
        });
        const dejaAJour =
            valeursActuelles.length === valeursCibles.length &&
            valeursActuelles.every(function (v, i) {
                return v === valeursCibles[i];
            });
        if (dejaAJour) {
            return;
        }

        enCours = true;
        try {
            const valeurEncoreValide = filtrees.some(function (item) {
                return item.value === valeurActuelle;
            });

            selectSousTheme.textContent = "";
            filtrees.forEach(function (item) {
                const option = document.createElement("option");
                option.value = item.value;
                option.textContent = item.text;
                if (item.themeId) {
                    option.setAttribute("data-theme-id", item.themeId);
                }
                if (valeurEncoreValide && item.value === valeurActuelle) {
                    option.selected = true;
                }
                selectSousTheme.appendChild(option);
            });

            if (!valeurEncoreValide) {
                selectSousTheme.value = "";
            }
        } finally {
            enCours = false;
        }
    }

    function initialiserTousLesFiltres() {
        document
            .querySelectorAll('select[name="theme"]')
            .forEach(synchroniserSousThemes);
    }

    // Phase de capture : met à jour le sous-thème avant l'envoi AJAX de Wagtail.
    document.addEventListener(
        "change",
        function (event) {
            if (event.target && event.target.matches('select[name="theme"]')) {
                synchroniserSousThemes(event.target);
            }
        },
        true
    );

    // Resynchronise uniquement quand Wagtail remplace le contenu direct de `#filters-drilldown`.
    const observateur = new MutationObserver(function () {
        if (!enCours) {
            initialiserTousLesFiltres();
        }
    });

    function demarrer() {
        initialiserTousLesFiltres();
        const conteneur = document.getElementById("filters-drilldown");
        if (conteneur) {
            observateur.observe(conteneur, { childList: true });
        }
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", demarrer);
    } else {
        demarrer();
    }
})();

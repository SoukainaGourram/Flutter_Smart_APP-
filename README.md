# Atelier Smart_App Supabase

Ce dossier accompagne l’atelier complet (ATELIER_COMPLET.md, DOCX et PDF dans l’archive de distribution).

1. `flutter create smart_app_supabase` puis `cd smart_app_supabase`.
2. Copier `lib/`, les ressources `assets/` et adapter `pubspec.yaml`.
3. `flutter pub get`.
4. Renseigner `lib/supabase_config.dart` avec Project URL et Publishable Key.
5. Facultatif : ajouter des images et adapter les widgets concernés.
6. Activer Authentication → Providers → Email dans Supabase.
7. `flutter run -d chrome`.

Attention : le flux de récupération implémente uniquement l’envoi de l’email. Le formulaire de nouveau mot de passe est un exercice supplémentaire.

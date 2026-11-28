# Atelier pratique — Flutter + Supabase Authentication
**Smart_App — Inscription, connexion, session et Drawer centré**
Version pédagogique : novembre 2026

## Objectifs pédagogiques

À la fin de cet atelier, l’étudiant sera capable de : (1) créer un projet Supabase ; (2) activer Email/Password ; (3) récupérer Project URL et Publishable Key ; (4) créer un projet Flutter distinct de Firebase ; (5) initialiser Supabase ; (6) implémenter inscription, connexion, maintien de session et déconnexion ; (7) afficher l’identité dans un Drawer centré ; (8) diagnostiquer les erreurs fréquentes et appliquer les précautions de sécurité.

## Contexte et fil de la discussion

Le projet de départ Smart_App utilisait trois vues Flutter : LoginPage, RegisterPage et HomePage. La version Firebase nécessitait firebase_options.dart, généré par flutterfire configure. Le premier essai échouait car ce fichier manquait ; une tentative ultérieure rencontrait une erreur Ruby/xcodeproj « XCLocalSwiftPackageReference » lors de la configuration iOS/macOS. La solution proposée pour le navigateur était de configurer seulement Web. Pour développer une alternative indépendante, une deuxième version s’appuie sur Supabase Auth et ne nécessite pas firebase_options.dart. On conserve le thème teal et le DrawerHeader centré. Ce document reconstitue le parcours pédagogique et regroupe le code final de la variante Supabase ; il n’est pas une retranscription littérale de tous les messages.

## Prérequis et durée

Prérequis : Flutter/Dart fonctionnels, Chrome installé, terminal Mac ou autre système, compte Supabase, notion de StatefulWidget et de Form. Durée indicative : 2 à 3 heures. Un navigateur et une connexion Internet sont nécessaires pour joindre le service Supabase.

## Architecture fonctionnelle

RegisterPage → supabase.auth.signUp() → confirmation email éventuelle → LoginPage → supabase.auth.signInWithPassword() → AuthGate → HomePage. HomePage → supabase.auth.signOut() → AuthGate → LoginPage. Le nom affiché provient des métadonnées utilisateur (full_name) et l’email de la session authentifiée.

## Étape 1 — Créer un projet Supabase

Ouvrir https://supabase.com/dashboard puis New project. Choisir l’organisation, le nom (exemple : smart-app-bousmah), une région proche et un mot de passe administrateur robuste pour la base de données. Créer le projet. Ne pas recopier le mot de passe administrateur dans le code Flutter.

## Étape 2 — Activer Email/Password

Dans le Dashboard : Authentication → Sign In / Providers (ou Providers selon l’interface) → Email. Vérifier que Email est activé. Garder Confirm Email activé pour un flux réaliste : l’utilisateur doit alors confirmer son adresse avant de pouvoir se connecter. La vérification peut être désactivée temporairement pour une démonstration, mais ce n’est pas recommandé en production.

## Étape 3 — Récupérer les paramètres

Dans le Dashboard, cliquer sur Connect ou Project Settings → API Keys. Copier la Project URL (https://…supabase.co) et la Publishable Key (sb_publishable_…). Ce sont des paramètres publics côté client. Ne jamais distribuer une clé secret ou service_role dans une application Flutter. Les accès aux tables devront être sécurisés avec Row Level Security (RLS).

## Étape 4 — Créer un projet Flutter indépendant

Dans un terminal, exécuter :
flutter create smart_app_supabase
cd smart_app_supabase
flutter pub add supabase_flutter

Copier les cinq fichiers Dart fournis dans l’archive et ajouter éventuellement des images logo.jpg et avatar.png dans assets/images/ si vous modifiez les widgets pour utiliser Image.asset ou AssetImage. Le code fourni fonctionne sans ces images. Une alternative consiste à copier lib/ et pubspec.yaml dans un projet Flutter fraîchement créé, puis flutter pub get.

## Étape 5 — Initialiser Supabase

La solution finale utilise le fichier séparé lib/supabase_config.dart pour stocker la Project URL et la Publishable Key. main.dart exécute WidgetsFlutterBinding.ensureInitialized(), puis Supabase.initialize(), puis runApp(). Le composant AuthGate choisit LoginPage ou HomePage selon auth.currentSession et écoute auth.onAuthStateChange pour reconstruire l’interface quand la session évolue.

## Étape 6 — Inscription et confirmation email

RegisterPage valide nom, email, mot de passe et confirmation du mot de passe. signUp(email, password, data: {display_name: …}) enregistre les métadonnées. Si la confirmation email est activée, la réponse renvoie normalement une session nulle : inviter l’utilisateur à ouvrir son email, puis à revenir se connecter. Sinon, la session peut être créée immédiatement. Configurer Authentication → URL Configuration pour les redirections de confirmation lors d’un déploiement Web ; les URL locales de Chrome peuvent changer entre deux exécutions.

## Étape 7 — Connexion et gestion de session

LoginPage appelle signInWithPassword(email, password). Ne pas naviguer manuellement vers /home : AuthGate affichera HomePage au changement de session. La session est généralement conservée par le SDK entre les redémarrages, sous réserve de validité et des paramètres du navigateur. Les erreurs AuthException sont présentées via SnackBar.

## Étape 8 — Mot de passe oublié

LoginPage appelle resetPasswordForEmail(email) : cela envoie une demande de récupération mais ne change pas encore le mot de passe. Un flux complet exige une page de nouveau mot de passe, une URL de retour autorisée dans Supabase et un appel à auth.updateUser(UserAttributes(password: ...)). Le service évite de révéler si un email existe. Les capacités d’envoi du service email par défaut sont limitées : prévoir SMTP personnalisé en production.

## Étape 9 — HomePage et Drawer centré

Dans HomePage, DrawerHeader + Column(mainAxisAlignment: center, crossAxisAlignment: center) centrent avatar, nom et email. Ce choix donne plus de contrôle que UserAccountsDrawerHeader. Le nom est récupéré depuis user.userMetadata["display_name"] et l’adresse depuis user.email. Le bouton Logout appelle signOut(), ce qui déclenche AuthGate.

## Étape 10 — Exécuter sans --dart-define

Parce que la configuration est écrite dans lib/supabase_config.dart, lancer simplement :
flutter pub get
flutter run -d chrome

Une autre stratégie abordée dans la discussion utilise --dart-define=SUPABASE_URL=... et --dart-define=SUPABASE_PUBLISHABLE_KEY=... avec String.fromEnvironment. Elle est facultative ; les paramètres --dart-define ne sont pas obligatoires si une autre source de configuration est employée. Les clés publishable ne sont pas secrètes dans une application cliente.

## Étape 11 — Scénario de validation

Test A : ouvrir Register et saisir une adresse valide, un nom et deux mots de passe identiques. Test B : contrôler Authentication → Users dans le Dashboard. Test C : confirmer l’email si demandé. Test D : se connecter et vérifier HomePage, nom, email et Drawer centré. Test E : recharger Chrome et vérifier la reprise de session. Test F : Logout, puis vérifier le retour LoginPage. Test G : demander un email de récupération (le changement effectif du mot de passe reste un prolongement). Test H : saisir des données invalides et examiner les messages.

## Dépannage

« lib/firebase_options.dart: No such file » : erreur de la version Firebase ; non applicable à Supabase. « XCLocalSwiftPackageReference » : problème Ruby/xcodeproj lié aux projets Apple ; non nécessaire pour tester la version Web Supabase. Erreur réseau : vérifier URL du projet et connexion Internet. Invalid API key : vérifier la Publishable Key. Email not confirmed : valider le lien reçu ou vérifier Confirm Email. « Image asset not found » (si vous ajoutez des images) : créer les fichiers correspondants et déclarer leur dossier dans pubspec.yaml. « Invalid login credentials » : vérifier identifiants et activation du compte. « Email rate limit exceeded » : vérifier les limites d’envoi et envisager SMTP.

## Sécurité et limites

Ne jamais utiliser une secret key ou service_role dans Flutter. Les valeurs URL/publishable sont visibles dans le client même si elles proviennent de --dart-define ; elles ne constituent pas des secrets. Activer et tester RLS avant d’ajouter des tables PostgreSQL accessibles depuis l’application. Le fait de masquer une page dans l’interface n’est pas une règle de sécurité côté serveur. Le code de cet atelier couvre l’envoi de l’email de récupération, mais pas encore l’interface de changement de mot de passe. Les items Chatbot, Profile et Settings du Drawer sont des emplacements sans écrans correspondants.

## Travail demandé / Exercices

Exercice 1 : créer un compte et démontrer la différence entre confirmation email activée et désactivée. Exercice 2 : remplacer le visuel du Drawer et expliquer mainAxisAlignment vs crossAxisAlignment. Exercice 3 : modifier la règle de validation du mot de passe et afficher un indicateur de chargement. Exercice 4 : écrire une page Profile qui lit full_name depuis userMetadata et le met à jour. Exercice 5 (avancé) : créer une table profiles avec RLS et associer chaque ligne à auth.uid(). Exercice 6 : réaliser une page de mise à jour du mot de passe après le lien de récupération.

## Questions de contrôle / corrigé succinct

1. Différence Firebase Auth / Supabase Auth ? → Deux services d’authentification ; le code SDK et la configuration diffèrent. 2. Pourquoi AuthGate ? → Pour réagir aux changements de session et choisir la page. 3. Pourquoi session peut-elle être nulle après signUp ? → Confirmation email activée. 4. Rôle de RLS ? → Appliquer côté base de données les permissions d’accès par utilisateur. 5. Pourquoi ne jamais placer service_role dans Flutter ? → Elle peut contourner les politiques RLS et donner des privilèges élevés. 6. Pourquoi préférer DrawerHeader ? → Pour contrôler librement l’alignement. 7. Que fait resetPasswordForEmail ? → Déclenche une récupération par email ; nécessite un flux complémentaire pour définir le nouveau mot de passe.

## Références officielles

https://supabase.com/docs/guides/getting-started/quickstarts/flutter
https://supabase.com/docs/guides/auth/passwords
https://supabase.com/docs/reference/dart/auth-signup
https://supabase.com/docs/reference/dart/auth-signinwithpassword
https://supabase.com/docs/guides/database/postgres/row-level-security

## Annexe — Code source complet

### pubspec.yaml

```yaml
name: smart_app_supabase
description: Atelier Flutter + Supabase Authentication
publish_to: none
version: 1.0.0+1

environment:
  sdk: '>=3.3.0 <4.0.0'

dependencies:
  flutter:
    sdk: flutter
  supabase_flutter: ^2.0.0

flutter:
  uses-material-design: true
  assets:
    - assets/images/

```

### lib/supabase_config.dart

```dart
// Configuration publique : remplacez ces exemples par votre projet.
// Ne jamais placer de secret key ou service_role dans Flutter.
class SupabaseConfig {
  static const String url = 'https://VOTRE-PROJET.supabase.co';
  static const String publishableKey = 'sb_publishable_VOTRE_CLE';
}

```

### lib/main.dart

```dart
import 'package:flutter/material.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

import 'supabase_config.dart';
import 'screens/home_page.dart';
import 'screens/login_page.dart';
import 'screens/register_page.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await Supabase.initialize(
    url: SupabaseConfig.url,
    publishableKey: SupabaseConfig.publishableKey,
  );
  runApp(const MyApp());
}

class MyApp extends StatelessWidget {
  const MyApp({super.key});

  @override
  Widget build(BuildContext context) => MaterialApp(
    debugShowCheckedModeBanner: false,
    title: 'Smart_App Supabase',
    theme: ThemeData(
      colorScheme: ColorScheme.fromSeed(seedColor: Colors.teal),
      useMaterial3: true,
    ),
    home: const AuthGate(),
    routes: {
      '/register': (_) => const RegisterPage(),
    },
  );
}

class AuthGate extends StatelessWidget {
  const AuthGate({super.key});

  @override
  Widget build(BuildContext context) {
    final auth = Supabase.instance.client.auth;
    return StreamBuilder<AuthState>(
      stream: auth.onAuthStateChange,
      builder: (context, snapshot) {
        // La session persistée peut déjà être disponible avant
        // le premier événement du flux.
        final session = auth.currentSession;
        return session == null ? const LoginPage() : const HomePage();
      },
    );
  }
}

```

### lib/screens/login_page.dart

```dart
import 'package:flutter/material.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

class LoginPage extends StatefulWidget {
  const LoginPage({super.key});

  @override
  State<LoginPage> createState() => _LoginPageState();
}

class _LoginPageState extends State<LoginPage> {
  final _formKey = GlobalKey<FormState>();
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();
  bool _passwordVisible = false;
  bool _loading = false;

  @override
  void dispose() {
    _emailController.dispose();
    _passwordController.dispose();
    super.dispose();
  }

  void _message(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(message)),
    );
  }

  Future<void> _login() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _loading = true);
    try {
      await Supabase.instance.client.auth.signInWithPassword(
        email: _emailController.text.trim(),
        password: _passwordController.text,
      );
      // AuthGate affiche automatiquement HomePage.
    } on AuthException catch (e) {
      _message('Connexion impossible : ${e.message}');
    } catch (_) {
      _message('Erreur de connexion. Vérifiez votre réseau.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _forgotPassword() async {
    final email = _emailController.text.trim();
    if (!RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(email)) {
      _message('Saisissez un email valide avant de réinitialiser le mot de passe.');
      return;
    }
    try {
      await Supabase.instance.client.auth.resetPasswordForEmail(email);
      _message('Si ce compte existe, un email de récupération sera envoyé.');
    } on AuthException catch (e) {
      _message('Erreur : ${e.message}');
    } catch (_) {
      _message('Envoi impossible pour le moment.');
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Connexion — Supabase'),
        centerTitle: true,
        backgroundColor: Colors.teal,
        foregroundColor: Colors.white,
      ),
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 440),
            child: Form(
              key: _formKey,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Icon(Icons.lock_person, size: 74, color: Colors.teal),
                  const SizedBox(height: 16),
                  const Text(
                    'Bienvenue sur Smart_App',
                    textAlign: TextAlign.center,
                    style: TextStyle(fontSize: 25, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 30),
                  TextFormField(
                    controller: _emailController,
                    keyboardType: TextInputType.emailAddress,
                    autofillHints: const [AutofillHints.email],
                    decoration: const InputDecoration(
                      labelText: 'Email',
                      prefixIcon: Icon(Icons.email_outlined),
                      border: OutlineInputBorder(),
                    ),
                    validator: (v) {
                      if (v == null ||
                          !RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
                              .hasMatch(v.trim())) {
                        return 'Email invalide';
                      }
                      return null;
                    },
                  ),
                  const SizedBox(height: 18),
                  TextFormField(
                    controller: _passwordController,
                    obscureText: !_passwordVisible,
                    autofillHints: const [AutofillHints.password],
                    decoration: InputDecoration(
                      labelText: 'Mot de passe',
                      prefixIcon: const Icon(Icons.lock_outline),
                      border: const OutlineInputBorder(),
                      suffixIcon: IconButton(
                        onPressed: () => setState(
                          () => _passwordVisible = !_passwordVisible,
                        ),
                        icon: Icon(_passwordVisible
                            ? Icons.visibility
                            : Icons.visibility_off),
                      ),
                    ),
                    validator: (v) => (v == null || v.isEmpty)
                        ? 'Mot de passe obligatoire'
                        : null,
                  ),
                  const SizedBox(height: 20),
                  FilledButton(
                    onPressed: _loading ? null : _login,
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: _loading
                          ? const SizedBox(
                              height: 20, width: 20,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Text('Se connecter'),
                    ),
                  ),
                  TextButton(
                    onPressed: _loading ? null : _forgotPassword,
                    child: const Text('Mot de passe oublié ?'),
                  ),
                  TextButton(
                    onPressed: _loading
                        ? null
                        : () => Navigator.pushNamed(context, '/register'),
                    child: const Text('Pas de compte ? S’inscrire'),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

```

### lib/screens/register_page.dart

```dart
import 'package:flutter/material.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

class RegisterPage extends StatefulWidget {
  const RegisterPage({super.key});

  @override
  State<RegisterPage> createState() => _RegisterPageState();
}

class _RegisterPageState extends State<RegisterPage> {
  final _formKey = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _email = TextEditingController();
  final _password = TextEditingController();
  final _confirm = TextEditingController();
  bool _loading = false;
  bool _visible = false;

  @override
  void dispose() {
    _name.dispose();
    _email.dispose();
    _password.dispose();
    _confirm.dispose();
    super.dispose();
  }

  Future<void> _register() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _loading = true);
    try {
      final result = await Supabase.instance.client.auth.signUp(
        email: _email.text.trim(),
        password: _password.text,
        data: {'display_name': _name.text.trim()},
      );
      if (!mounted) return;
      if (result.session == null) {
        // Confirmation email activée : l'utilisateur n'est pas connecté.
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Vérifiez votre email pour confirmer le compte.'),
          duration: Duration(seconds: 6),
        ));
        Navigator.pop(context);
      } else {
        // Déjà connecté : fermer la page d'inscription puis AuthGate ouvre Home.
        Navigator.pop(context);
      }
    } on AuthException catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Inscription impossible : ${e.message}')),
      );
    } catch (_) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Erreur réseau pendant l’inscription.')),
      );
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Créer un compte')),
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 440),
            child: Form(
              key: _formKey,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Icon(Icons.person_add_alt_1, size: 68, color: Colors.teal),
                  const SizedBox(height: 22),
                  TextFormField(
                    controller: _name,
                    decoration: const InputDecoration(
                      labelText: 'Nom affiché',
                      prefixIcon: Icon(Icons.person),
                      border: OutlineInputBorder(),
                    ),
                    validator: (v) => v == null || v.trim().isEmpty
                        ? 'Indiquez votre nom' : null,
                  ),
                  const SizedBox(height: 16),
                  TextFormField(
                    controller: _email,
                    keyboardType: TextInputType.emailAddress,
                    decoration: const InputDecoration(
                      labelText: 'Email',
                      prefixIcon: Icon(Icons.email),
                      border: OutlineInputBorder(),
                    ),
                    validator: (v) => v == null ||
                            !RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
                                .hasMatch(v.trim())
                        ? 'Email invalide' : null,
                  ),
                  const SizedBox(height: 16),
                  TextFormField(
                    controller: _password,
                    obscureText: !_visible,
                    decoration: InputDecoration(
                      labelText: 'Mot de passe (6 caractères min.)',
                      prefixIcon: const Icon(Icons.lock),
                      border: const OutlineInputBorder(),
                      suffixIcon: IconButton(
                        onPressed: () => setState(() => _visible = !_visible),
                        icon: Icon(_visible ? Icons.visibility : Icons.visibility_off),
                      ),
                    ),
                    validator: (v) => v == null || v.length < 6
                        ? 'Au moins 6 caractères' : null,
                  ),
                  const SizedBox(height: 16),
                  TextFormField(
                    controller: _confirm,
                    obscureText: !_visible,
                    decoration: const InputDecoration(
                      labelText: 'Confirmer le mot de passe',
                      prefixIcon: Icon(Icons.lock_outline),
                      border: OutlineInputBorder(),
                    ),
                    validator: (v) => v != _password.text
                        ? 'Les mots de passe ne correspondent pas' : null,
                  ),
                  const SizedBox(height: 22),
                  FilledButton(
                    onPressed: _loading ? null : _register,
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: _loading
                          ? const SizedBox(
                              width: 20, height: 20,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Text('Créer mon compte'),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

```

### lib/screens/home_page.dart

```dart
import 'package:flutter/material.dart';
import 'package:supabase_flutter/supabase_flutter.dart';

class HomePage extends StatelessWidget {
  const HomePage({super.key});

  Future<void> _logout(BuildContext context) async {
    try {
      await Supabase.instance.client.auth.signOut();
      // AuthGate revient à LoginPage, sans navigation manuelle.
    } on AuthException catch (e) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Déconnexion impossible : ${e.message}')),
      );
    } catch (_) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Erreur réseau pendant la déconnexion.')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final user = Supabase.instance.client.auth.currentUser;
    final displayName = user?.userMetadata?['display_name']?.toString();
    final name = displayName != null && displayName.trim().isNotEmpty
        ? displayName : 'Smart_App User';

    return Scaffold(
      appBar: AppBar(
        title: const Text('Smart_App — Supabase'),
        centerTitle: true,
        backgroundColor: Colors.teal,
        foregroundColor: Colors.white,
      ),
      drawer: Drawer(
        child: ListView(
          padding: EdgeInsets.zero,
          children: [
            DrawerHeader(
              decoration: const BoxDecoration(color: Colors.teal),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                crossAxisAlignment: CrossAxisAlignment.center,
                children: [
                  const CircleAvatar(
                    radius: 36,
                    backgroundColor: Colors.white,
                    child: Icon(Icons.person, size: 44, color: Colors.teal),
                  ),
                  const SizedBox(height: 10),
                  Text(name,
                      textAlign: TextAlign.center,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                          color: Colors.white,
                          fontWeight: FontWeight.bold,
                          fontSize: 17)),
                  const SizedBox(height: 3),
                  Text(user?.email ?? 'Email indisponible',
                      textAlign: TextAlign.center,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(color: Colors.white70)),
                ],
              ),
            ),
            ListTile(
              leading: const Icon(Icons.home),
              title: const Text('Accueil'),
              onTap: () => Navigator.pop(context),
            ),
            ListTile(
              leading: const Icon(Icons.chat),
              title: const Text('EMSI Chatbot'),
              onTap: () => Navigator.pop(context),
            ),
            const Divider(),
            ListTile(
              leading: const Icon(Icons.logout),
              title: const Text('Déconnexion'),
              onTap: () {
                Navigator.pop(context);
                _logout(context);
              },
            ),
          ],
        ),
      ),
      body: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.verified_user, color: Colors.teal, size: 60),
            const SizedBox(height: 12),
            Text('Bienvenue, $name !',
                style: const TextStyle(fontSize: 22)),
            const SizedBox(height: 6),
            const Text('Session authentifiée avec Supabase'),
          ],
        ),
      ),
    );
  }
}

```

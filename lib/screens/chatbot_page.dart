import 'dart:convert';
import 'dart:async';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:image_picker/image_picker.dart';

// ─────────────────────────────────────────────
// Modèle d'un message dans le chat
// ─────────────────────────────────────────────
class ChatMessage {
  final String text;
  final bool isUser;
  final String? imageBase64;
  final List<dynamic>? sources;

  const ChatMessage({
    required this.text,
    required this.isUser,
    this.imageBase64,
    this.sources,
  });
}

// ─────────────────────────────────────────────
// Page ChatBot EMSI — MultiModal RAG
// ─────────────────────────────────────────────
class ChatBotPage extends StatefulWidget {
  const ChatBotPage({super.key});

  @override
  State<ChatBotPage> createState() => _ChatBotPageState();
}

class _ChatBotPageState extends State<ChatBotPage> {
  // URL dynamique selon la plateforme (Web / Windows: localhost, Android emulator: 10.0.2.2)
  String _customApiUrl = '';

  String get _apiBase {
    if (_customApiUrl.isNotEmpty) return _customApiUrl;
    if (kIsWeb) return 'http://127.0.0.1:8000';
    if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
      return 'http://10.0.2.2:8000';
    }
    return 'http://127.0.0.1:8000';
  }

  final List<ChatMessage> _messages = [];
  final TextEditingController _controller = TextEditingController();
  final ScrollController _scroll = ScrollController();
  bool _loading = false;
  int _waitSeconds = 0;
  Timer? _waitTimer;
  Uint8List? _pendingImageBytes;
  String? _pendingImageName;

  @override
  void dispose() {
    _controller.dispose();
    _scroll.dispose();
    _waitTimer?.cancel();
    super.dispose();
  }

  void _scrollToBottom() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scroll.hasClients) {
        _scroll.animateTo(
          _scroll.position.maxScrollExtent,
          duration: const Duration(milliseconds: 300),
          curve: Curves.easeOut,
        );
      }
    });
  }

  Future<void> _pickImage(ImageSource source) async {
    try {
      final picker = ImagePicker();
      final picked = await picker.pickImage(
        source: source,
        imageQuality: 75,
        maxWidth: 1024,
      );
      if (picked != null) {
        final bytes = await picked.readAsBytes();
        setState(() {
          _pendingImageBytes = bytes;
          _pendingImageName = picked.name;
        });
      }
    } catch (e) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Erreur sélection image : $e')),
      );
    }
  }

  Future<void> _send() async {
    final text = _controller.text.trim();
    if (text.isEmpty && _pendingImageBytes == null) return;

    String? imageBase64;
    if (_pendingImageBytes != null) {
      imageBase64 = base64Encode(_pendingImageBytes!);
    }

    setState(() {
      _messages.add(ChatMessage(
        text: text,
        isUser: true,
        imageBase64: imageBase64,
      ));
      _loading = true;
      _waitSeconds = 0;
      _pendingImageBytes = null;
      _pendingImageName = null;
    });
    _controller.clear();
    _scrollToBottom();

    // Compteur de secondes d'attente
    _waitTimer = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) setState(() => _waitSeconds++);
    });

    try {
      final uri = Uri.parse('$_apiBase/chat');
      final response = await http
          .post(
            uri,
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode({
              'message': text,
              if (imageBase64 != null) 'image_base64': imageBase64,
            }),
          )
          .timeout(const Duration(seconds: 300)); // 5 min pour Ollama

      if (response.statusCode == 200) {
        final data = jsonDecode(utf8.decode(response.bodyBytes));
        final botReply = data['response']?.toString() ?? 'Aucune réponse reçue.';
        final sources = data['sources'] as List<dynamic>?;

        setState(() {
          _messages.add(ChatMessage(
            text: botReply,
            isUser: false,
            sources: sources,
          ));
        });
      } else {
        setState(() {
          _messages.add(ChatMessage(
            text: '⚠️ Erreur serveur FastAPI (${response.statusCode})',
            isUser: false,
          ));
        });
      }
    } catch (e) {
      final detail = e.toString();
      final hint = detail.contains('Timeout') || detail.contains('timeout')
          ? '⏱️ Ollama met du temps à répondre (modèle en cours de chargement).\nRéessaie dans 30 secondes.'
          : detail.contains('Connection refused') || detail.contains('Failed host lookup')
              ? '🔌 Backend non joignable.\nLance : python main.py\ndans le dossier backend/'
              : '🔌 Erreur : $detail';
      setState(() {
        _messages.add(ChatMessage(
          text: hint,
          isUser: false,
        ));
      });
    } finally {
      _waitTimer?.cancel();
      _waitTimer = null;
      if (mounted) setState(() { _loading = false; _waitSeconds = 0; });
      _scrollToBottom();
    }
  }

  void _showSettingsDialog() {
    final ipCtrl = TextEditingController(text: _apiBase);
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Configuration API'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text(
              'Adresse du serveur FastAPI backend :',
              style: TextStyle(fontSize: 13),
            ),
            const SizedBox(height: 10),
            TextField(
              controller: ipCtrl,
              decoration: const InputDecoration(
                border: OutlineInputBorder(),
                hintText: 'http://127.0.0.1:8000',
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Annuler'),
          ),
          FilledButton(
            onPressed: () {
              setState(() => _customApiUrl = ipCtrl.text.trim());
              Navigator.pop(ctx);
            },
            child: const Text('Enregistrer'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('EMSI ChatBot', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
            Text(
              'RAG Multimodal • $_apiBase',
              style: const TextStyle(fontSize: 11, color: Colors.white70),
            ),
          ],
        ),
        backgroundColor: Colors.teal,
        foregroundColor: Colors.white,
        actions: [
          IconButton(
            tooltip: 'Configurer l\'URL du serveur',
            icon: const Icon(Icons.settings),
            onPressed: _showSettingsDialog,
          ),
          IconButton(
            tooltip: 'Effacer la conversation',
            icon: const Icon(Icons.delete_sweep_outlined),
            onPressed: () => setState(() => _messages.clear()),
          ),
        ],
      ),
      body: Column(
        children: [
          Expanded(
            child: _messages.isEmpty
                ? _buildEmptyState()
                : ListView.builder(
                    controller: _scroll,
                    padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 8),
                    itemCount: _messages.length,
                    itemBuilder: (_, i) => _MessageBubble(msg: _messages[i]),
                  ),
          ),
          if (_loading)
            Padding(
              padding: const EdgeInsets.only(left: 16, bottom: 8, right: 16),
              child: Row(
                children: [
                  const SizedBox(
                    width: 16,
                    height: 16,
                    child: CircularProgressIndicator(strokeWidth: 2, color: Colors.teal),
                  ),
                  const SizedBox(width: 10),
                  Text(
                    _waitSeconds < 10
                        ? '🔍 Recherche dans la brochure EMSI...'
                        : _waitSeconds < 30
                            ? '🤖 Ollama génère la réponse... (${_waitSeconds}s)'
                            : '⏳ Génération en cours... (${_waitSeconds}s — patience, Ollama réfléchit)',
                    style: const TextStyle(fontSize: 12, color: Colors.grey, fontStyle: FontStyle.italic),
                  ),
                ],
              ),
            ),
          if (_pendingImageBytes != null)
            Container(
              margin: const EdgeInsets.fromLTRB(12, 4, 12, 0),
              padding: const EdgeInsets.all(8),
              decoration: BoxDecoration(
                color: Colors.teal.shade50,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: Colors.teal.shade200),
              ),
              child: Row(
                children: [
                  ClipRRect(
                    borderRadius: BorderRadius.circular(8),
                    child: Image.memory(
                      _pendingImageBytes!,
                      height: 60,
                      width: 60,
                      fit: BoxFit.cover,
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'Image sélectionnée pour analyse',
                          style: TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
                        ),
                        Text(
                          _pendingImageName ?? 'Photo prête',
                          style: const TextStyle(fontSize: 11, color: Colors.grey),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ],
                    ),
                  ),
                  IconButton(
                    icon: const Icon(Icons.close, size: 20),
                    onPressed: () => setState(() {
                      _pendingImageBytes = null;
                      _pendingImageName = null;
                    }),
                  ),
                ],
              ),
            ),
          _buildInputBar(),
        ],
      ),
    );
  }

  Widget _buildEmptyState() {
    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Image.asset(
              'assets/emsi_logo.png',
              height: 75,
              fit: BoxFit.contain,
            ),
            const SizedBox(height: 16),
            const Text(
              'EMSI Multimodal ChatBot',
              style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold, color: Colors.teal),
            ),
            const SizedBox(height: 8),
            const Text(
              'Posez une question ou envoyez une photo extraite de la brochure EMSI pour l\'identifier et obtenir les informations.',
              textAlign: TextAlign.center,
              style: TextStyle(color: Colors.grey, fontSize: 14),
            ),
            const SizedBox(height: 20),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              alignment: WrapAlignment.center,
              children: [
                ActionChip(
                  avatar: const Icon(Icons.help_outline, size: 16, color: Colors.teal),
                  label: const Text('Filières ingénieur ?'),
                  onPressed: () {
                    _controller.text = 'Quelles sont les filières d\'ingénierie enseignées à l\'EMSI ?';
                    _send();
                  },
                ),
                ActionChip(
                  avatar: const Icon(Icons.image_search, size: 16, color: Colors.teal),
                  label: const Text('Identifier une photo'),
                  onPressed: () => _pickImage(ImageSource.gallery),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildInputBar() {
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(8, 6, 8, 8),
        child: Row(
          children: [
            IconButton(
              tooltip: 'Galerie',
              icon: const Icon(Icons.photo_library_outlined, color: Colors.teal),
              onPressed: _loading ? null : () => _pickImage(ImageSource.gallery),
            ),
            IconButton(
              tooltip: 'Caméra',
              icon: const Icon(Icons.camera_alt_outlined, color: Colors.teal),
              onPressed: _loading ? null : () => _pickImage(ImageSource.camera),
            ),
            Expanded(
              child: TextField(
                controller: _controller,
                minLines: 1,
                maxLines: 4,
                textInputAction: TextInputAction.send,
                onSubmitted: (_) => _loading ? null : _send(),
                decoration: InputDecoration(
                  hintText: 'Posez une question ou commentez la photo...',
                  filled: true,
                  fillColor: Colors.grey.shade100,
                  contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(24),
                    borderSide: BorderSide.none,
                  ),
                ),
              ),
            ),
            const SizedBox(width: 6),
            FilledButton(
              style: FilledButton.styleFrom(
                backgroundColor: Colors.teal,
                shape: const CircleBorder(),
                padding: const EdgeInsets.all(14),
              ),
              onPressed: _loading ? null : _send,
              child: const Icon(Icons.send, color: Colors.white, size: 20),
            ),
          ],
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────
// Bulle de message avec affichage des sources RAG
// ─────────────────────────────────────────────
class _MessageBubble extends StatelessWidget {
  final ChatMessage msg;
  const _MessageBubble({required this.msg});

  @override
  Widget build(BuildContext context) {
    final isUser = msg.isUser;
    return Align(
      alignment: isUser ? Alignment.centerRight : Alignment.centerLeft,
      child: Container(
        margin: const EdgeInsets.symmetric(vertical: 4, horizontal: 6),
        constraints: BoxConstraints(maxWidth: MediaQuery.of(context).size.width * 0.82),
        decoration: BoxDecoration(
          color: isUser ? Colors.teal : Colors.grey.shade100,
          borderRadius: BorderRadius.only(
            topLeft: const Radius.circular(16),
            topRight: const Radius.circular(16),
            bottomLeft: Radius.circular(isUser ? 16 : 4),
            bottomRight: Radius.circular(isUser ? 4 : 16),
          ),
          boxShadow: [
            BoxShadow(
              color: Colors.black.withOpacity(0.04),
              blurRadius: 4,
              offset: const Offset(0, 2),
            )
          ],
        ),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (msg.imageBase64 != null) ...[
              ClipRRect(
                borderRadius: BorderRadius.circular(10),
                child: Image.memory(
                  base64Decode(msg.imageBase64!),
                  width: double.infinity,
                  fit: BoxFit.cover,
                ),
              ),
              const SizedBox(height: 8),
            ],
            if (msg.text.isNotEmpty)
              SelectableText(
                msg.text,
                style: TextStyle(
                  color: isUser ? Colors.white : Colors.black87,
                  fontSize: 14.5,
                  height: 1.35,
                ),
              ),
            if (msg.sources != null && msg.sources!.isNotEmpty) ...[
              const SizedBox(height: 10),
              // ── Images extraites de la brochure ──────────────────
              Builder(builder: (context) {
                final imgSources = msg.sources!
                    .where((s) => s['type'] == 'image' && s['image_base64'] != null)
                    .toList();
                if (imgSources.isEmpty) return const SizedBox.shrink();
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Row(
                      children: [
                        Icon(Icons.image_search, size: 14, color: Colors.amber),
                        SizedBox(width: 6),
                        Text(
                          'Images trouvées dans la brochure :',
                          style: TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.bold,
                            color: Colors.amber,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: imgSources.map((s) {
                        final page = s['page'] ?? '?';
                        final b64 = s['image_base64'] as String;
                        return Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            ClipRRect(
                              borderRadius: BorderRadius.circular(8),
                              child: Image.memory(
                                base64Decode(b64),
                                width: 200,
                                fit: BoxFit.contain,
                              ),
                            ),
                            const SizedBox(height: 2),
                            Text(
                              '📄 Page $page',
                              style: const TextStyle(fontSize: 10, color: Colors.grey),
                            ),
                          ],
                        );
                      }).toList(),
                    ),
                    const SizedBox(height: 8),
                  ],
                );
              }),
              // ── Chips sources ─────────────────────────────────────
              Container(
                padding: const EdgeInsets.all(8),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: Colors.teal.shade100),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Row(
                      children: [
                        Icon(Icons.menu_book, size: 14, color: Colors.teal),
                        SizedBox(width: 6),
                        Text(
                          'Sources trouvées dans la Brochure EMSI :',
                          style: TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.bold,
                            color: Colors.teal,
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 4),
                    Wrap(
                      spacing: 6,
                      runSpacing: 4,
                      children: msg.sources!.map((s) {
                        final type = s['type'] ?? 'ref';
                        final page = s['page'] ?? '?';
                        final score = s['score'] != null ? ' (${(s['score'] * 100).toInt()}%)' : '';
                        return Chip(
                          visualDensity: VisualDensity.compact,
                          padding: EdgeInsets.zero,
                          labelPadding: const EdgeInsets.symmetric(horizontal: 6),
                          label: Text(
                            '$type • Page $page$score',
                            style: const TextStyle(fontSize: 10),
                          ),
                          backgroundColor: type == 'image' ? Colors.amber.shade50 : Colors.teal.shade50,
                          avatar: Icon(
                            type == 'image' ? Icons.image : Icons.description,
                            size: 12,
                            color: type == 'image' ? Colors.amber.shade800 : Colors.teal,
                          ),
                        );
                      }).toList(),
                    ),
                  ],
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

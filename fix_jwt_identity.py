#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Script pour corriger automatiquement tous les usages incorrects de get_jwt_identity()
qui traitent l'identity comme un dictionnaire au lieu d'une string.
"""
import re
import os

def fix_file(file_path):
    """Corrige un fichier donné."""
    print(f"Traitement de {file_path}...")
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception as e:
        print(f"Erreur lecture: {e}")
        return False
    
    original_content = content
    
    # 1. Ajouter get_jwt à l'import si manquant
    import_pattern = r'from flask_jwt_extended import ([^)]+)'
    match = re.search(import_pattern, content)
    
    if match:
        imports = match.group(1)
        print(f"  Imports actuels: {imports}")
        if 'get_jwt' not in imports and 'get_jwt_identity' in imports:
            # Ajouter get_jwt après get_jwt_identity
            new_imports = imports.replace('get_jwt_identity', 'get_jwt_identity, get_jwt')
            content = content.replace(match.group(0), f'from flask_jwt_extended import {new_imports}')
            print(f"  ✓ Import get_jwt ajouté")
    
    # 2. Remplacer les usages de identity = get_jwt_identity()
    pattern = r'(\s+)identity = get_jwt_identity\(\)'
    matches = re.findall(pattern, content)
    
    if matches:
        print(f"  Trouvé {len(matches)} occurrences de 'identity = get_jwt_identity()'")
        
        # Remplacer identity = get_jwt_identity() par user_id et claims
        content = re.sub(
            pattern,
            r'\1user_id = int(get_jwt_identity())\n\1claims = get_jwt()',
            content
        )
        
        # Remplacer identity['role'] par claims.get('role')
        content = re.sub(r"identity\['role'\]", "claims.get('role')", content)
        print(f"  ✓ Remplacé identity['role'] par claims.get('role')")
        
        # Remplacer identity['user_id'] par user_id
        content = re.sub(r"identity\['user_id'\]", "user_id", content)
        print(f"  ✓ Remplacé identity['user_id'] par user_id")
        
        # Remplacer identity['phone'] par claims.get('phone')
        content = re.sub(r"identity\['phone'\]", "claims.get('phone')", content)
        print(f"  ✓ Remplacé identity['phone'] par claims.get('phone')")
    
    if content != original_content:
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
            print(f"  ✓ Fichier sauvegardé")
            return True
        except Exception as e:
            print(f"  Erreur écriture: {e}")
            return False
    else:
        print(f"  - Aucune modification nécessaire")
    return False

def main():
    """Fonction principale."""
    print("="*60)
    print("Correction des usages JWT identity dans les routes")
    print("="*60)
    
    # Dossier routes
    routes_dir = os.path.join(os.path.dirname(__file__), 'routes')
    print(f"\nDossier routes: {routes_dir}\n")
    
    # Fichiers à corriger
    files_to_fix = [
        'agents.py',
        'clients.py',
        'deliveries.py',
        'orders.py',
        'system.py'
    ]
    
    fixed_count = 0
    for filename in files_to_fix:
        file_path = os.path.join(routes_dir, filename)
        print(f"\n[{filename}]")
        if os.path.exists(file_path):
            if fix_file(file_path):
                print(f"✅ {filename} - Corrigé")
                fixed_count += 1
            else:
                print(f"ℹ️ {filename} - Aucune modification")
        else:
            print(f"❌ {filename} - Fichier non trouvé: {file_path}")
    
    print("\n" + "="*60)
    print(f"Terminé: {fixed_count} fichiers corrigés")
    print("="*60)

if __name__ == '__main__':
    main()

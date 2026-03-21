#!/usr/bin/env python3
"""
Training Curves Visualization Script
Generates plots from training_curves.json

Usage:
    python plot_training_curves.py --instance <instance_name>
    python plot_training_curves.py  # Default: scheme_i
"""

import json
import argparse
import sys
from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import numpy as np
from datetime import datetime


def load_training_data(instance_name: str = "scheme_i") -> dict:
    """Load training curves from JSON file"""
    json_path = Path(__file__).parent / f"results/{instance_name}/logs/training_curves.json"
    
    if not json_path.exists():
        print(f"Error: Training curves not found at {json_path}")
        sys.exit(1)
    
    with open(json_path, 'r') as f:
        return json.load(f)


def plot_loss_curves(data: dict, instance_name: str):
    """Plot training and validation loss curves"""
    fig, axes = plt.subplots(2, 3, figsize=(15, 10))
    fig.suptitle(f'Training Loss Curves - {instance_name}', fontsize=16, fontweight='bold')
    
    train_history = data.get('train_history', {})
    val_history = data.get('val_history', {})
    
    loss_keys = ['time_loss', 'room_loss', 'feasibility_loss', 'violation_loss', 'total_loss']
    colors_train = plt.cm.Blues(0.7)
    colors_val = plt.cm.Greens(0.7)
    
    for idx, loss_key in enumerate(loss_keys):
        ax = axes.flatten()[idx]
        
        train_vals = train_history.get(loss_key, [])
        val_vals = val_history.get(loss_key, [])
        train_epochs = range(1, len(train_vals) + 1)
        
        # Calculate validation epoch spacing (val recorded every N epochs)
        if len(train_vals) > 0 and len(val_vals) > 0:
            val_interval = len(train_vals) // len(val_vals)
            val_epochs = range(val_interval, len(train_vals) + 1, val_interval)
        else:
            val_epochs = range(1, len(val_vals) + 1)
        
        if train_vals:
            ax.plot(train_epochs, train_vals, label='Train', linewidth=2, color=colors_train)
        if val_vals:
            ax.plot(val_epochs, val_vals, label='Validation', linewidth=2, color=colors_val, linestyle='--', marker='o', markersize=4)
        
        ax.set_xlabel('Epoch', fontsize=10)
        ax.set_ylabel('Loss', fontsize=10)
        ax.set_title(loss_key.replace('_', ' ').title(), fontsize=11, fontweight='bold')
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=9)
        
        # Format y-axis to handle very small values
        if train_vals:
            ax.ticklabel_format(style='scientific', axis='y', scilimits=(0, 0))
    
    # Remove extra subplot
    axes.flatten()[-1].remove()
    
    plt.tight_layout()
    output_path = Path(__file__).parent / f"results/{instance_name}/logs/loss_curves.png"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    print(f"✓ Saved loss curves to {output_path}")
    plt.close()


def plot_total_loss_detailed(data: dict, instance_name: str):
    """Plot total loss with detailed view and statistics"""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    fig.suptitle(f'Total Loss Analysis - {instance_name}', fontsize=14, fontweight='bold')
    
    train_total = data.get('train_history', {}).get('total_loss', [])
    val_total = data.get('val_history', {}).get('total_loss', [])
    
    train_epochs = range(1, len(train_total) + 1)
    
    # Calculate validation epoch spacing
    if len(train_total) > 0 and len(val_total) > 0:
        val_interval = len(train_total) // len(val_total)
        val_epochs = range(val_interval, len(train_total) + 1, val_interval)
    else:
        val_epochs = range(1, len(val_total) + 1)
    
    # Left plot: Full curve
    ax1.plot(train_epochs, train_total, label='Train', linewidth=2, color='#1f77b4')
    ax1.plot(val_epochs, val_total, label='Validation', linewidth=2, color='#ff7f0e', linestyle='--', marker='o', markersize=4)
    ax1.set_xlabel('Epoch', fontsize=11)
    ax1.set_ylabel('Total Loss', fontsize=11)
    ax1.set_title('Full Training Trajectory', fontsize=12, fontweight='bold')
    ax1.grid(True, alpha=0.3)
    ax1.legend(fontsize=10)
    ax1.ticklabel_format(style='scientific', axis='y', scilimits=(0, 0))
    
    # Right plot: Zoomed in on last 20% of epochs to see convergence
    zoom_start = int(len(train_total) * 0.8)
    zoom_epochs = range(zoom_start, len(train_total))
    
    ax2.plot(zoom_epochs, train_total[zoom_start:], label='Train', linewidth=2, color='#1f77b4')
    
    # Filter validation data for zoomed range
    if len(train_total) > 0 and len(val_total) > 0:
        val_interval = len(train_total) // len(val_total)
        val_zoom_epochs = [e for e in val_epochs if e >= zoom_start]
        val_zoom_indices = [(e - val_interval) // val_interval for e in val_zoom_epochs if (e - val_interval) % val_interval == 0]
        val_zoom_indices = [i for i in range(len(val_total)) if (i + 1) * val_interval >= zoom_start]
        val_zoom_vals = [val_total[i] for i in val_zoom_indices]
        val_zoom_epochs_actual = [(i + 1) * val_interval for i in val_zoom_indices]
        
        if val_zoom_epochs_actual:
            ax2.plot(val_zoom_epochs_actual, val_zoom_vals, label='Validation', linewidth=2, color='#ff7f0e', linestyle='--', marker='o', markersize=4)
    
    ax2.set_xlabel('Epoch', fontsize=11)
    ax2.set_ylabel('Total Loss', fontsize=11)
    ax2.set_title(f'Zoom: Last 20% Epochs ({zoom_start}-{len(train_total)})', fontsize=12, fontweight='bold')
    ax2.grid(True, alpha=0.3)
    ax2.legend(fontsize=10)
    
    plt.tight_layout()
    output_path = Path(__file__).parent / f"results/{instance_name}/logs/total_loss_analysis.png"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    print(f"✓ Saved total loss analysis to {output_path}")
    plt.close()


def plot_loss_components(data: dict, instance_name: str):
    """Plot stacked area chart of loss components"""
    fig, ax = plt.subplots(figsize=(14, 6))
    fig.suptitle(f'Loss Components Over Training - {instance_name}', fontsize=14, fontweight='bold')
    
    train_history = data.get('train_history', {})
    
    time_loss = train_history.get('time_loss', [])
    room_loss = train_history.get('room_loss', [])
    feasibility_loss = train_history.get('feasibility_loss', [])
    violation_loss = train_history.get('violation_loss', [])
    
    epochs = range(1, len(time_loss) + 1)
    
    # Create stacked area chart
    ax.stackplot(epochs, time_loss, room_loss, feasibility_loss, violation_loss,
                 labels=['Time Loss', 'Room Loss', 'Feasibility Loss', 'Violation Loss'],
                 colors=['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728'],
                 alpha=0.8)
    
    ax.set_xlabel('Epoch', fontsize=11)
    ax.set_ylabel('Loss Value', fontsize=11)
    ax.set_title('Stacked Loss Components', fontsize=12, fontweight='bold')
    ax.legend(loc='upper right', fontsize=10)
    ax.grid(True, alpha=0.3)
    ax.ticklabel_format(style='scientific', axis='y', scilimits=(0, 0))
    
    plt.tight_layout()
    output_path = Path(__file__).parent / f"results/{instance_name}/logs/loss_components.png"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    print(f"✓ Saved loss components plot to {output_path}")
    plt.close()


def print_training_statistics(data: dict):
    """Print training statistics"""
    print("\n" + "="*60)
    print("TRAINING STATISTICS")
    print("="*60)
    
    train_history = data.get('train_history', {})
    val_history = data.get('val_history', {})
    
    loss_keys = ['time_loss', 'room_loss', 'feasibility_loss', 'violation_loss', 'total_loss']
    
    for loss_key in loss_keys:
        train_vals = np.array(train_history.get(loss_key, []))
        val_vals = np.array(val_history.get(loss_key, []))
        
        if len(train_vals) > 0:
            print(f"\n{loss_key.upper().replace('_', ' ')}:")
            print(f"  Train Loss:")
            print(f"    Initial: {train_vals[0]:.10f}")
            print(f"    Final:   {train_vals[-1]:.10f}")
            print(f"    Min:     {train_vals.min():.10f} (Epoch {train_vals.argmin() + 1})")
            print(f"    Max:     {train_vals.max():.10f} (Epoch {train_vals.argmax() + 1})")
            print(f"    Mean:    {train_vals.mean():.10f}")
            print(f"    Improvement: {((train_vals[0] - train_vals[-1]) / train_vals[0] * 100):.2f}%" 
                  if train_vals[0] > 0 else "    Improvement: N/A")
        
        if len(val_vals) > 0:
            print(f"  Validation Loss:")
            print(f"    Initial: {val_vals[0]:.10f}")
            print(f"    Final:   {val_vals[-1]:.10f}")
            print(f"    Min:     {val_vals.min():.10f} (Epoch {val_vals.argmin() + 1})")
            print(f"    Max:     {val_vals.max():.10f}")
            print(f"    Mean:    {val_vals.mean():.10f}")
    
    print("\n" + "="*60 + "\n")


def main():
    parser = argparse.ArgumentParser(
        description='Generate visualization plots from training curves JSON'
    )
    parser.add_argument(
        '--instance',
        type=str,
        default='scheme_i',
        help='Instance name (default: scheme_i)'
    )
    parser.add_argument(
        '--skip-stats',
        action='store_true',
        help='Skip printing statistics'
    )
    
    args = parser.parse_args()
    
    print(f"\n📊 Loading training data for '{args.instance}'...")
    data = load_training_data(args.instance)
    
    print(f"📈 Generating plots...")
    plot_loss_curves(data, args.instance)
    plot_total_loss_detailed(data, args.instance)
    plot_loss_components(data, args.instance)
    
    if not args.skip_stats:
        print_training_statistics(data)
    
    print(f"✅ All plots generated successfully!")


if __name__ == '__main__':
    main()

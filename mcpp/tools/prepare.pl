#!/usr/bin/env perl
# Run inside an upstream OpenSSL tree after `perl Configure ...`.
#
# Reads the configuration OpenSSL's own build system computed (configdata.pm) and
# writes a JSON description of what libcrypto + libssl are built from: the C and
# assembly sources, the generated files they need, the macros and the system libraries.
# With --make <make program> it also runs `build_generated` for the files the
# closure needs, so a unix tree ends up holding every generated header and C file.
#
# The walk is OpenSSL's own: libcrypto and libssl are the only static libraries
# the closure starts from (apps, tests, fuzzers and the FIPS module are not part
# of it), and a library's providers support sources are reached through `depends`.
use strict;
use warnings;
use lib '.';
use configdata;
use JSON::PP;

my ($make, $out) = (undef, 'mcpp_prepare.json');
while (@ARGV) {
    my $arg = shift @ARGV;
    if    ($arg eq '--make') { $make = shift @ARGV }
    elsif ($arg eq '--out')  { $out  = shift @ARGV }
    else { die "unknown argument: $arg\n" }
}

sub norm { my ($p) = @_; $p =~ s{\\}{/}g; $p =~ s{^\./}{}; return $p }

my (%visited, %sources, %generated);
sub visit {
    my ($name) = @_;
    return if $visited{$name}++;
    if (!exists $unified_info{sources}{$name}) {
        die "Unexpected library source: $name\n" unless $name =~ /\.(c|s|S)$/;
        $sources{$name} = 1;
        $generated{$name} = 1 if exists $unified_info{generate}{$name};
        return;
    }
    for my $dep (@{$unified_info{depends}{$name} // []}) {
        if (exists $unified_info{sources}{$dep}) {
            visit($dep);
        } elsif (exists $unified_info{generate}{$dep} && $dep =~ /\.(c|h|s|S|inc)$/) {
            $generated{$dep} = 1;
        }
    }
    visit($_) for @{$unified_info{sources}{$name}};
}
visit('libcrypto');
visit('libssl');

if (defined $make) {
    system($make, 'build_generated', sort keys %generated) == 0
        or die "OpenSSL source generation failed: $?\n";
    for my $src (keys %sources) {
        die "Missing OpenSSL source: $src\n" unless -f $src;
    }
}

# Flags: collect every token the Makefile would pass to a library object.
sub tokens {
    my @v;
    for my $x (@_) {
        next unless defined $x;
        push @v, ref $x eq 'ARRAY' ? tokens(@$x) : split(' ', $x);
    }
    return @v;
}
my (@defines, %seen);
for my $t (tokens($target{defines}, $target{lib_defines}, $config{defines}, $config{lib_defines},
                  $unified_info{defines}{libcrypto}, $unified_info{defines}{libssl})) {
    $t =~ s/^-D//;
    push @defines, $t unless $seen{$t}++;
}
for my $t (tokens($target{cppflags}, $target{lib_cppflags}, $config{cppflags}, $config{lib_cppflags})) {
    next unless $t =~ /^-D(.+)/;
    push @defines, $1 unless $seen{$1}++;
}

my %result = (
    target    => $config{target},
    version   => "$config{major}.$config{minor}.$config{patch}",
    options   => $config{options},
    sources   => [ sort map { norm($_) } keys %sources ],
    generated => [ sort map { norm($_) } keys %generated ],
    defines   => \@defines,
    ex_libs   => join(' ', tokens($target{ex_libs})),
    cflags    => join(' ', tokens($target{cflags}, $config{CFLAGS})),
    bn_ops    => $target{bn_ops},
    includes  => { libcrypto => $unified_info{includes}{libcrypto} // [],
                   libssl    => $unified_info{includes}{libssl}    // [] },
);
open my $fh, '>', $out or die "$out: $!\n";
binmode $fh;
print {$fh} JSON::PP->new->canonical->pretty->encode(\%result);
close $fh or die "$out: $!\n";
